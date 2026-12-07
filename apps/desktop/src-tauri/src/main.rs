// LastKnownGood desktop shell: authenticated sidecar ownership and recovery UI.

use std::fs;
use std::io::{Read, Write};
use std::net::{TcpListener, TcpStream};
use std::path::{Path, PathBuf};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

use serde_json::{json, Value};
use tauri::{AppHandle, Manager, RunEvent, State, WebviewUrl, WebviewWindowBuilder};
use tauri_plugin_shell::process::{CommandChild, CommandEvent};
use tauri_plugin_shell::ShellExt;

struct BackendRuntime {
    child: Option<CommandChild>,
    data_dir: PathBuf,
}

struct BackendProcess(Mutex<BackendRuntime>);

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
    let child = state
        .0
        .lock()
        .ok()
        .and_then(|mut runtime| runtime.child.take());
    if let Some(child) = child {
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
    let mut token = launch_token();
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
            run_recovery_action
        ])
        .setup(|app| {
            let data_dir =
                resolve_data_dir(&app.path().home_dir()?, std::env::var_os("LKG_DATA_DIR"))?;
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
            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("error while building the LastKnownGood application")
        .run(|app_handle, event| {
            if let RunEvent::Exit = event {
                stop_backend(&app_handle.state::<BackendProcess>());
            }
        });
}

#[cfg(test)]
mod tests {
    use super::launch_token;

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
    fn launch_tokens_are_random_and_256_bits() {
        let first = launch_token();
        let second = launch_token();
        assert_eq!(first.len(), 64);
        assert_eq!(second.len(), 64);
        assert_ne!(first, second);
        assert!(first.bytes().all(|byte| byte.is_ascii_hexdigit()));
    }
}
