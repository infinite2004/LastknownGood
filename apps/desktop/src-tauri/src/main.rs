// LastKnownGood desktop shell: authenticated sidecar ownership and recovery UI.

use std::fs;
use std::io::{Read, Write};
use std::net::{TcpListener, TcpStream};
use std::path::{Path, PathBuf};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

use serde_json::{json, Value};
use tauri::{
    AppHandle, LogicalSize, Manager, PhysicalPosition, PhysicalSize, RunEvent, State, WebviewUrl,
    WebviewWindow, WebviewWindowBuilder,
};
use tauri_plugin_shell::process::{CommandChild, CommandEvent};
use tauri_plugin_shell::ShellExt;

struct BackendRuntime {
    child: Option<CommandChild>,
    data_dir: PathBuf,
}

struct BackendProcess(Mutex<BackendRuntime>);

#[derive(Clone, Copy)]
struct BenchGeometry {
    size: PhysicalSize<u32>,
    position: PhysicalPosition<i32>,
    maximized: bool,
}

struct BenchOverlayState(Mutex<Option<BenchGeometry>>);

struct LocalSpeechJob {
    id: String,
    child: std::process::Child,
    started: Instant,
}

impl Drop for LocalSpeechJob {
    fn drop(&mut self) {
        let _ = self.child.kill();
        let _ = self.child.wait();
    }
}

struct LocalSpeechState(Mutex<Option<LocalSpeechJob>>);

fn validate_readback(id: &str, text: Option<&str>) -> Result<(), String> {
    if id.len() != 36 || !id.bytes().all(|b| b.is_ascii_hexdigit() || b == b'-') {
        return Err("Invalid playback identifier.".into());
    }
    if let Some(text) = text {
        if text.trim().is_empty()
            || text.len() > 1000
            || text.chars().any(char::is_control)
            || text.contains('[')
            || text.contains(']')
        {
            return Err(
                "Readback requires bounded plain text; use the visible result instead.".into(),
            );
        }
    }
    Ok(())
}

/// Fixed macOS local speech operation. No shell, paths, options, credentials,
/// network, recording, or physical actions may be supplied by the caller.
#[tauri::command]
fn local_benchmark_readback(
    window: WebviewWindow,
    state: State<'_, LocalSpeechState>,
    action: String,
    id: String,
    text: Option<String>,
) -> Result<String, String> {
    if window.label() != "main" || !cfg!(target_os = "macos") {
        return Err("Local readback is available in the main macOS application only.".into());
    }
    validate_readback(&id, text.as_deref())?;
    let mut active = state
        .0
        .lock()
        .map_err(|_| "Local playback unavailable.".to_string())?;
    if let Some(job) = active.as_mut() {
        if job.started.elapsed() >= Duration::from_secs(90) {
            let matches = job.id == id;
            *active = None;
            if matches && action == "status" {
                return Err("Local playback timed out.".into());
            }
        } else if let Some(status) = job
            .child
            .try_wait()
            .map_err(|_| "Playback status unavailable.".to_string())?
        {
            let matches = job.id == id;
            *active = None;
            if matches && action == "status" && !status.success() {
                return Err("Local playback did not complete.".into());
            }
        }
    }
    match action.as_str() {
        "status" if text.is_none() => Ok(if active.as_ref().is_some_and(|job| job.id == id) {
            "playing"
        } else {
            "finished"
        }
        .into()),
        "stop" if text.is_none() => {
            if active.as_ref().is_some_and(|job| job.id == id) {
                *active = None;
            }
            Ok("stopped".into())
        }
        "start" => {
            let text = text.ok_or_else(|| "Missing readback text.".to_string())?;
            if active.is_some() {
                return Err("Another local readback is active.".into());
            }
            // Samantha is an installed macOS voice. Do not select network voices or download one.
            use std::process::{Command, Stdio};
            let child = Command::new("/usr/bin/say")
                .args(["-v", "Samantha", "-r", "185", "-f", "-"])
                .stdin(Stdio::piped())
                .stdout(Stdio::null())
                .stderr(Stdio::null())
                .spawn()
                .map_err(|_| "Local macOS voice unavailable.".to_string())?;
            let mut job = LocalSpeechJob {
                id,
                child,
                started: Instant::now(),
            };
            job.child
                .stdin
                .take()
                .ok_or_else(|| "Local playback unavailable.".to_string())?
                .write_all(text.as_bytes())
                .map_err(|_| "Local playback did not start.".to_string())?;
            *active = Some(job);
            Ok("playing".into())
        }
        _ => Err("Unsupported local playback operation.".into()),
    }
}

fn restore_bench_window(window: &WebviewWindow, geometry: BenchGeometry) -> Result<(), String> {
    // Unpin first, even if a later window-geometry operation fails.
    window.set_always_on_top(false).map_err(|e| e.to_string())?;
    window
        .set_min_size(Some(LogicalSize::new(340.0, 320.0)))
        .map_err(|e| e.to_string())?;
    window
        .set_position(geometry.position)
        .map_err(|e| e.to_string())?;
    window.set_size(geometry.size).map_err(|e| e.to_string())?;
    window
        .set_min_size(Some(LogicalSize::new(1080.0, 700.0)))
        .map_err(|e| e.to_string())?;
    if geometry.maximized {
        window.maximize().map_err(|e| e.to_string())?;
    }
    Ok(())
}

#[tauri::command]
fn set_bench_overlay(
    window: WebviewWindow,
    state: State<'_, BenchOverlayState>,
    enabled: bool,
) -> Result<(), String> {
    if window.label() != "main" {
        return Err("Bench mode is available only in the main LastKnownGood window.".into());
    }
    let mut saved = state
        .0
        .lock()
        .map_err(|_| "Bench window state is unavailable.".to_string())?;
    if !enabled {
        if let Some(geometry) = *saved {
            restore_bench_window(&window, geometry)?;
            *saved = None;
        }
        return Ok(());
    }
    if let Some(geometry) = *saved {
        if window.is_always_on_top().map_err(|e| e.to_string())? {
            return Ok(());
        }
        restore_bench_window(&window, geometry)?;
        *saved = None;
    }
    if window.is_fullscreen().map_err(|e| e.to_string())? {
        return Err("Exit full screen before pinning Bench Companion.".into());
    }
    let geometry = BenchGeometry {
        size: window.inner_size().map_err(|e| e.to_string())?,
        position: window.outer_position().map_err(|e| e.to_string())?,
        maximized: window.is_maximized().map_err(|e| e.to_string())?,
    };
    *saved = Some(geometry);
    let result = (|| -> Result<(), String> {
        if geometry.maximized {
            window.unmaximize().map_err(|e| e.to_string())?;
        }
        window
            .set_min_size(Some(LogicalSize::new(340.0, 320.0)))
            .map_err(|e| e.to_string())?;
        window
            .set_size(LogicalSize::new(420.0, 560.0))
            .map_err(|e| e.to_string())?;
        if let Some(monitor) = window.current_monitor().map_err(|e| e.to_string())? {
            let scale = monitor.scale_factor();
            let position = monitor.position();
            let width = (420.0 * scale).round() as i32;
            let inset = (24.0 * scale).round() as i32;
            let x = position.x + (monitor.size().width as i32 - width - inset).max(0);
            let y = position.y + (52.0 * scale).round() as i32;
            window
                .set_position(PhysicalPosition::new(x, y))
                .map_err(|e| e.to_string())?;
        }
        window.set_always_on_top(true).map_err(|e| e.to_string())?;
        Ok(())
    })();
    if let Err(error) = result {
        if restore_bench_window(&window, geometry).is_ok() {
            *saved = None;
        }
        return Err(error);
    }
    Ok(())
}

fn resolve_data_dir(
    home: &Path,
    override_path: Option<std::ffi::OsString>,
) -> std::io::Result<PathBuf> {
    match override_path {
        Some(value) => {
            let path = PathBuf::from(value);
            if !path.is_absolute() {
                return Err(std::io::Error::new(
                    std::io::ErrorKind::InvalidInput,
                    "LKG_DATA_DIR must be an absolute directory path; refusing default-data fallback",
                ));
            }
            Ok(path)
        }
        None => Ok(home.join("Library/Application Support/LastKnownGood")),
    }
}

fn validate_native_test_root(data: &Path, home: &Path) -> std::io::Result<()> {
    use std::os::unix::fs::{MetadataExt, PermissionsExt};
    let temporary = std::env::temp_dir().canonicalize()?;
    let default = home.join("Library/Application Support/LastKnownGood");
    let canonical = data.canonicalize()?;
    let marker = data.join(".native-test-owner");
    if !data.is_absolute()
        || canonical != data
        || !data.starts_with(&temporary)
        || data == temporary
        || data.starts_with(&default)
        || default.starts_with(data)
        || !data.is_dir()
        || fs::symlink_metadata(&marker)?.file_type().is_symlink()
        || !marker.is_file()
        || fs::metadata(data)?.uid() != fs::metadata(&marker)?.uid()
        || fs::metadata(data)?.permissions().mode() & 0o077 != 0
        || fs::metadata(marker)?.permissions().mode() & 0o077 != 0
    {
        return Err(std::io::Error::new(std::io::ErrorKind::InvalidInput,
            "Unsafe native test root; refusing ordinary application data, aliases or non-private directories"));
    }
    Ok(())
}

fn native_test_mode() -> bool {
    std::env::var("LKG_NATIVE_TEST_MODE").is_ok_and(|value| value == "1")
}

#[tauri::command]
fn quit_application(app: AppHandle) {
    app.exit(0);
}

fn install_native_test_control(app: &AppHandle, root: PathBuf) {
    if !native_test_mode() {
        return;
    }
    let handle = app.clone();
    let expected = std::env::var("LKG_NATIVE_TEST_TOKEN").unwrap_or_default();
    std::thread::spawn(move || {
        let deadline = Instant::now() + Duration::from_secs(120);
        while Instant::now() < deadline {
            let command = root.join(".native-test-control.json");
            if let Ok(contents) = fs::read_to_string(&command) {
                if let Ok(value) = serde_json::from_str::<Value>(&contents) {
                    if value["token"].as_str() == Some(expected.as_str())
                        && value["action"] == "ui_quit"
                    {
                        if let Some(window) = handle.get_webview_window("main") {
                            let _ = window.eval("window.__TAURI__.core.invoke('quit_application')");
                        }
                        break;
                    }
                }
            }
            std::thread::sleep(Duration::from_millis(100));
        }
    });
}

fn free_port() -> u16 {
    TcpListener::bind("127.0.0.1:0")
        .and_then(|listener| listener.local_addr())
        .map(|addr| addr.port())
        .unwrap_or(8724)
}

fn launch_token() -> String {
    let mut bytes = [0_u8; 32];
    getrandom::getrandom(&mut bytes).expect("operating-system random generation failed");
    hex::encode(bytes)
}

fn backend_healthy(port: u16) -> bool {
    let Ok(mut stream) = TcpStream::connect(("127.0.0.1", port)) else {
        return false;
    };
    let _ = stream.set_read_timeout(Some(Duration::from_millis(800)));
    let request = format!(
        "GET /api/v1/health HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nConnection: close\r\n\r\n"
    );
    if stream.write_all(request.as_bytes()).is_err() {
        return false;
    }
    let mut response = String::new();
    let _ = stream.read_to_string(&mut response);
    (response.starts_with("HTTP/1.1 200") || response.starts_with("HTTP/1.0 200"))
        && response.contains("\"ready\":true")
}

fn set_startup_state(app: &AppHandle, value: &Value) {
    let Some(window) = app.get_webview_window("startup") else {
        return;
    };
    if let Ok(serialized) = serde_json::to_string(value) {
        let _ = window.eval(format!("window.setStartupState?.({serialized});"));
    }
}

fn read_startup_state(data_dir: &Path) -> Option<Value> {
    let contents = fs::read_to_string(data_dir.join("settings/startup-status.json")).ok()?;
    serde_json::from_str(&contents).ok()
}

fn wait_for_backend(
    app: &AppHandle,
    port: u16,
    data_dir: &Path,
    terminated: &Arc<Mutex<Option<String>>>,
    timeout: Duration,
) -> bool {
    let deadline = Instant::now() + timeout;
    let mut previous_status = String::new();
    while Instant::now() < deadline {
        if backend_healthy(port) {
            return true;
        }
        if let Some(status) = read_startup_state(data_dir) {
            let serialized = status.to_string();
            if serialized != previous_status {
                set_startup_state(app, &status);
                previous_status = serialized;
            }
        }
        if terminated.lock().is_ok_and(|status| status.is_some()) {
            break;
        }
        std::thread::sleep(Duration::from_millis(200));
    }
    false
}

fn stop_backend(state: &BackendProcess) {
    let (child, root) = match state.0.lock() {
        Ok(mut runtime) => (runtime.child.take(), runtime.data_dir.clone()),
        Err(_) => return,
    };
    if let Some(child) = child {
        let bootloader = child.pid();
        let process_file = root.join("settings/backend-process.json");
        let target = fs::read_to_string(process_file)
            .ok()
            .and_then(|value| serde_json::from_str::<Value>(&value).ok())
            .filter(|value| value["desktop_pid"].as_u64() == Some(u64::from(std::process::id())))
            .and_then(|value| value["pid"].as_u64())
            .and_then(|pid| u32::try_from(pid).ok())
            .filter(|pid| *pid > 1)
            .filter(|pid| {
                std::process::Command::new("/bin/ps")
                    .args(["-p", &pid.to_string(), "-o", "ppid="])
                    .output()
                    .is_ok_and(|output| {
                        String::from_utf8_lossy(&output.stdout).trim() == bootloader.to_string()
                    })
            })
            .unwrap_or(bootloader);
        let _ = std::process::Command::new("/bin/kill")
            .args(["-TERM", &target.to_string()])
            .status();
        let deadline = Instant::now() + Duration::from_secs(20);
        while Instant::now() < deadline {
            if read_startup_state(&root).is_some_and(|status| status["phase"] == "stopped") {
                break;
            }
            let alive = std::process::Command::new("/bin/kill")
                .args(["-0", &target.to_string()])
                .stderr(std::process::Stdio::null())
                .status()
                .is_ok_and(|status| status.success());
            if !alive {
                break;
            }
            std::thread::sleep(Duration::from_millis(100));
        }
        let _ = child.kill();
    }
}

fn show_main_window(app: &AppHandle, port: u16, token: &str) -> Result<(), String> {
    if app.get_webview_window("main").is_none() {
        let init_script = format!(
            "window.__LKG_BACKEND__ = 'http://127.0.0.1:{port}';window.__LKG_LAUNCH_TOKEN__ = '{token}';"
        );
        WebviewWindowBuilder::new(app, "main", WebviewUrl::default())
            .title("LastKnownGood")
            .inner_size(1360.0, 860.0)
            .min_inner_size(1080.0, 700.0)
            .disable_drag_drop_handler()
            .initialization_script(&init_script)
            .build()
            .map_err(|error| error.to_string())?;
    }
    if let Some(startup) = app.get_webview_window("startup") {
        startup.close().map_err(|error| error.to_string())?;
    }
    Ok(())
}

fn start_backend(app: &AppHandle, state: &BackendProcess) -> Result<(), String> {
    stop_backend(state);
    let port = free_port();
    let mut token = if native_test_mode() {
        std::env::var("LKG_NATIVE_TEST_TOKEN")
            .map_err(|_| "Native-test authentication token is missing".to_string())?
    } else {
        launch_token()
    };
    let data_dir = state
        .0
        .lock()
        .map_err(|_| "backend state lock was poisoned".to_string())?
        .data_dir
        .clone();
    set_startup_state(
        app,
        &json!({"phase":"starting","message":"Starting the private local backend…"}),
    );

    let sidecar = app
        .shell()
        .sidecar("lkg-backend")
        .map_err(|error| format!("sidecar_missing: {error}"))?
        .env("LKG_PORT", port.to_string())
        .env("LKG_HOST", "127.0.0.1")
        .env("LKG_DATA_DIR", data_dir.as_os_str())
        .env("LKG_PARENT_PID", std::process::id().to_string())
        .env("LKG_LAUNCH_TOKEN", token.clone());
    let (mut events, child) = sidecar
        .spawn()
        .map_err(|error| format!("sidecar_spawn_failed: {error}"))?;
    state
        .0
        .lock()
        .map_err(|_| "backend state lock was poisoned".to_string())?
        .child = Some(child);

    let terminated = Arc::new(Mutex::new(None));
    let termination_sink = Arc::clone(&terminated);
    tauri::async_runtime::spawn(async move {
        while let Some(event) = events.recv().await {
            match event {
                CommandEvent::Stdout(line) | CommandEvent::Stderr(line) => {
                    eprintln!("[backend] {}", String::from_utf8_lossy(&line));
                }
                CommandEvent::Terminated(status) => {
                    if let Ok(mut sink) = termination_sink.lock() {
                        *sink = Some(format!("{status:?}"));
                    }
                    break;
                }
                _ => {}
            }
        }
    });

    if wait_for_backend(app, port, &data_dir, &terminated, Duration::from_secs(30)) {
        set_startup_state(
            app,
            &json!({"phase":"ready","message":"Your workspace is ready."}),
        );
        let result = show_main_window(app, port, &token);
        token.clear();
        return result;
    }

    let exit = terminated
        .lock()
        .ok()
        .and_then(|status| status.clone())
        .unwrap_or_else(|| "not available".to_string());
    let persisted = read_startup_state(&data_dir).unwrap_or_else(|| json!({}));
    let message = persisted
        .get("message")
        .and_then(Value::as_str)
        .unwrap_or("The local backend did not become ready. Your data was not erased.");
    let code = persisted
        .get("error_code")
        .and_then(Value::as_str)
        .unwrap_or("backend_not_ready");
    set_startup_state(
        app,
        &json!({
            "phase":"failed",
            "message":format!("{message} Sidecar exit: {exit}"),
            "error_code":code,
            "data_path":data_dir,
            "log_path":data_dir.join("logs/backend.log")
        }),
    );
    token.clear();
    Err(format!("{code}: {message}"))
}

#[tauri::command]
fn retry_backend(app: AppHandle, state: State<'_, BackendProcess>) -> Result<String, String> {
    start_backend(&app, &state)?;
    Ok("Backend started successfully.".to_string())
}

fn open_path(path: &Path) -> Result<String, String> {
    std::process::Command::new("/usr/bin/open")
        .arg(path)
        .spawn()
        .map_err(|error| format!("Could not open {}: {error}", path.display()))?;
    Ok(format!("Opened {}", path.display()))
}

#[tauri::command]
fn open_logs(state: State<'_, BackendProcess>) -> Result<String, String> {
    let path = state
        .0
        .lock()
        .map_err(|_| "backend state lock was poisoned".to_string())?
        .data_dir
        .join("logs");
    fs::create_dir_all(&path).map_err(|error| error.to_string())?;
    open_path(&path)
}

#[tauri::command]
fn open_data_folder(state: State<'_, BackendProcess>) -> Result<String, String> {
    let path = state
        .0
        .lock()
        .map_err(|_| "backend state lock was poisoned".to_string())?
        .data_dir
        .clone();
    fs::create_dir_all(&path).map_err(|error| error.to_string())?;
    open_path(&path)
}

#[tauri::command]
fn select_directory(kind: String) -> Result<Option<String>, String> {
    let prompt = match kind.as_str() {
        "firmware" => "Choose the firmware folder LastKnownGood may read",
        "git" => "Choose the Git repository folder LastKnownGood may read",
        "capture" => "Choose a dedicated photo transfer folder (optional, experimental)",
        _ => return Err("Unsupported directory-selection purpose.".to_string()),
    };
    let script = format!("POSIX path of (choose folder with prompt \"{prompt}\")");
    let output = std::process::Command::new("/usr/bin/osascript")
        .args(["-e", script.as_str()])
        .output()
        .map_err(|error| format!("Could not open the macOS folder chooser: {error}"))?;
    if !output.status.success() {
        let error = String::from_utf8_lossy(&output.stderr);
        if error.contains("-128") {
            return Ok(None);
        }
        return Err(format!("The macOS folder chooser failed: {}", error.trim()));
    }
    let selected = String::from_utf8(output.stdout)
        .map_err(|_| "The selected path was not valid UTF-8.".to_string())?
        .trim()
        .to_string();
    Ok((!selected.is_empty()).then_some(selected))
}

#[tauri::command]
fn select_data_import() -> Result<Option<String>, String> {
    let script = "POSIX path of (choose file with prompt \"Choose a LastKnownGood full-data export\" of type {\"public.zip-archive\"})";
    let output = std::process::Command::new("/usr/bin/osascript")
        .args(["-e", script])
        .output()
        .map_err(|error| format!("Could not open the macOS file chooser: {error}"))?;
    if !output.status.success() {
        let error = String::from_utf8_lossy(&output.stderr);
        if error.contains("-128") {
            return Ok(None);
        }
        return Err(format!("The macOS file chooser failed: {}", error.trim()));
    }
    let selected = String::from_utf8(output.stdout)
        .map_err(|_| "The selected path was not valid UTF-8.".to_string())?
        .trim()
        .to_string();
    Ok((!selected.is_empty()).then_some(selected))
}

#[tauri::command]
async fn run_recovery_action(
    app: AppHandle,
    state: State<'_, BackendProcess>,
    action: String,
    confirmation: String,
    archive: Option<String>,
) -> Result<String, String> {
    if !matches!(
        action.as_str(),
        "restore-latest" | "export" | "import" | "safe-reset"
    ) {
        return Err("Unsupported recovery action.".to_string());
    }
    if action == "safe-reset" && confirmation != "RESET" {
        return Err("Safe reset requires the exact confirmation RESET.".to_string());
    }
    if action == "import" && confirmation != "IMPORT" {
        return Err("Full-data import requires the exact confirmation IMPORT.".to_string());
    }
    stop_backend(&state);
    let data_dir = state
        .0
        .lock()
        .map_err(|_| "backend state lock was poisoned".to_string())?
        .data_dir
        .clone();
    let token = launch_token();
    let mut command = app
        .shell()
        .sidecar("lkg-backend")
        .map_err(|error| error.to_string())?
        .env("LKG_DATA_DIR", data_dir.as_os_str())
        .env("LKG_PARENT_PID", std::process::id().to_string())
        .env("LKG_LAUNCH_TOKEN", token)
        .args(["--recovery-action", action.as_str()]);
    if action == "safe-reset" {
        command = command.args(["--confirm", confirmation.as_str()]);
    } else if action == "import" {
        let selected = archive
            .as_deref()
            .ok_or_else(|| "Choose a full-data export before importing.".to_string())?;
        command = command.args(["--confirm", confirmation.as_str(), "--archive", selected]);
    }
    let (mut events, child) = command.spawn().map_err(|error| error.to_string())?;
    state
        .0
        .lock()
        .map_err(|_| "backend state lock was poisoned".to_string())?
        .child = Some(child);
    let mut output = String::new();
    while let Some(event) = events.recv().await {
        match event {
            CommandEvent::Stdout(line) => output.push_str(&String::from_utf8_lossy(&line)),
            CommandEvent::Stderr(line) => {
                eprintln!("[recovery] {}", String::from_utf8_lossy(&line))
            }
            CommandEvent::Terminated(_) => break,
            _ => {}
        }
    }
    if let Ok(mut runtime) = state.0.lock() {
        runtime.child = None;
    }
    let result: Value = serde_json::from_str(output.trim())
        .map_err(|_| "Recovery command returned an invalid response.".to_string())?;
    if result.get("status").and_then(Value::as_str) != Some("ok") {
        return Err(result
            .get("error")
            .and_then(Value::as_str)
            .unwrap_or("Recovery action failed.")
            .to_string());
    }
    let message = match action.as_str() {
        "export" => format!(
            "Recovery export created at {}",
            result["archive"].as_str().unwrap_or("the exports folder")
        ),
        "restore-latest" => {
            "Latest verified backup restored. Choose Retry startup to continue.".to_string()
        }
        "import" => {
            if let Some(main) = app.get_webview_window("main") {
                let _ = main.close();
            }
            start_backend(&app, &state)?;
            "Full-data import verified and activated. LastKnownGood restarted with the imported data."
                .to_string()
        }
        _ => format!(
            "Safe reset complete. Previous data preserved at {}",
            result["previous_data"]
                .as_str()
                .unwrap_or("a timestamped folder")
        ),
    };
    Ok(message)
}

fn main() {
    tauri::Builder::default()
        .plugin(tauri_plugin_shell::init())
        .invoke_handler(tauri::generate_handler![
            retry_backend,
            open_logs,
            open_data_folder,
            select_directory,
            select_data_import,
            run_recovery_action,
            set_bench_overlay,
            local_benchmark_readback,
            quit_application
        ])
        .setup(|app| {
            let data_dir =
                resolve_data_dir(&app.path().home_dir()?, std::env::var_os("LKG_DATA_DIR"))?;
            if native_test_mode() {
                validate_native_test_root(&data_dir, &app.path().home_dir()?)?;
                let expected_db = format!(
                    "sqlite:///{}",
                    data_dir.join("database/last-known-good.db").display()
                );
                if std::env::var("LKG_DATABASE_URL").ok().as_deref() != Some(expected_db.as_str())
                    || std::env::var("LKG_AI_PROVIDER").ok().as_deref() != Some("mock")
                    || std::env::var("LKG_SEED_DEMO_PROJECT").ok().as_deref() != Some("false")
                    || std::env::var("LKG_NATIVE_TEST_TOKEN").map_or(true, |token| token.len() < 32)
                {
                    return Err(std::io::Error::new(
                        std::io::ErrorKind::InvalidInput,
                        "Incomplete native-test isolation settings",
                    )
                    .into());
                }
            }
            let test_root = data_dir.clone();
            app.manage(BenchOverlayState(Mutex::new(None)));
            app.manage(LocalSpeechState(Mutex::new(None)));
            app.manage(BackendProcess(Mutex::new(BackendRuntime {
                child: None,
                data_dir,
            })));
            WebviewWindowBuilder::new(app, "startup", WebviewUrl::App("startup.html".into()))
                .title("Starting LastKnownGood")
                .inner_size(760.0, 600.0)
                .min_inner_size(640.0, 520.0)
                .resizable(true)
                .build()?;
            let handle = app.handle().clone();
            if let Err(error) = start_backend(&handle, &app.state::<BackendProcess>()) {
                eprintln!("[shell] {error}");
            }
            install_native_test_control(&handle, test_root);
            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("error while building the LastKnownGood application")
        .run(|app_handle, event| {
            if let RunEvent::Exit = event {
                if let Some(speech) = app_handle.try_state::<LocalSpeechState>() {
                    if let Ok(mut active) = speech.0.lock() {
                        *active = None;
                    }
                }
                stop_backend(&app_handle.state::<BackendProcess>());
            }
        });
}

#[cfg(test)]
mod tests {
    use super::launch_token;

    #[test]
    fn native_test_roots_reject_aliases_and_ordinary_data() {
        use std::fs;
        use std::os::unix::fs::{symlink, PermissionsExt};
        let root = std::env::temp_dir()
            .canonicalize()
            .unwrap()
            .join(format!("lkg-native-unit-{}", super::launch_token()));
        fs::create_dir(&root).unwrap();
        fs::set_permissions(&root, fs::Permissions::from_mode(0o700)).unwrap();
        let marker = root.join(".native-test-owner");
        fs::write(&marker, "synthetic owner").unwrap();
        fs::set_permissions(&marker, fs::Permissions::from_mode(0o600)).unwrap();
        let home = root.parent().unwrap().join("synthetic-home-outside-root");
        assert!(super::validate_native_test_root(&root, &home).is_ok());
        let alias = root.with_extension("alias");
        symlink(&root, &alias).unwrap();
        assert!(super::validate_native_test_root(&alias, &home).is_err());
        assert!(super::validate_native_test_root(&root, &root).is_err());
        fs::remove_file(alias).unwrap();
        fs::remove_dir_all(root).unwrap();
    }

    #[test]
    fn explicit_data_directory_never_falls_back_to_real_user_data() {
        let home = std::path::Path::new("/synthetic/home");
        assert_eq!(
            super::resolve_data_dir(home, Some("/tmp/lkg-isolated-data".into())).unwrap(),
            std::path::PathBuf::from("/tmp/lkg-isolated-data")
        );
        assert!(super::resolve_data_dir(home, Some("relative-data".into())).is_err());
        assert!(super::resolve_data_dir(home, Some("".into())).is_err());
        assert_eq!(
            super::resolve_data_dir(home, None).unwrap(),
            home.join("Library/Application Support/LastKnownGood")
        );
    }

    #[test]
    fn readback_text_is_bounded_and_plain() {
        let id = "12345678-1234-1234-1234-123456789abc";
        assert!(super::validate_readback(id, Some("Review saved source.")).is_ok());
        assert!(super::validate_readback(id, Some("[[rate 999]]")).is_err());
        assert!(super::validate_readback(id, Some("line\nline")).is_err());
        assert!(super::validate_readback(id, Some(&"a".repeat(1001))).is_err());
        assert!(super::validate_readback("invalid", None).is_err());
    }

    #[test]
    fn launch_tokens_are_random_and_256_bits() {
        let first = launch_token();
        let second = launch_token();
        assert_eq!(first.len(), 64);
        assert_eq!(second.len(), 64);
        assert_ne!(first, second);
        assert!(first.bytes().all(|byte| byte.is_ascii_hexdigit()));
    }
}
