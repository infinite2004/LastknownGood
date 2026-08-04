// LastKnownGood desktop shell.
//
// Responsibilities:
//   1. Pick a free localhost port.
//   2. Spawn the bundled Python backend (PyInstaller sidecar `lkg-backend`)
//      bound to that port.
//   3. Wait until GET /api/v1/health answers.
//   4. Create the main window with `window.__LKG_BACKEND__` injected so the
//      frontend talks to the right port.
//   5. Kill the sidecar when the app exits.
//
// The backend only ever binds 127.0.0.1 — nothing is exposed on the network.

use std::io::{Read, Write};
use std::net::{TcpListener, TcpStream};
use std::sync::Mutex;
use std::time::{Duration, Instant};

use tauri::{Manager, RunEvent, WebviewUrl, WebviewWindowBuilder};
use tauri_plugin_shell::process::{CommandChild, CommandEvent};
use tauri_plugin_shell::ShellExt;

struct BackendProcess(Mutex<Option<CommandChild>>);

/// Ask the OS for a free port by binding port 0 and reading what we got.
fn free_port() -> u16 {
    TcpListener::bind("127.0.0.1:0")
        .and_then(|listener| listener.local_addr())
        .map(|addr| addr.port())
        .unwrap_or(8724)
}

/// Minimal HTTP health probe over a raw TCP stream (no HTTP client dependency).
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
    response.starts_with("HTTP/1.1 200") || response.starts_with("HTTP/1.0 200")
}

fn wait_for_backend(port: u16, timeout: Duration) -> bool {
    let deadline = Instant::now() + timeout;
    while Instant::now() < deadline {
        if backend_healthy(port) {
            return true;
        }
        std::thread::sleep(Duration::from_millis(200));
    }
    false
}

fn main() {
    tauri::Builder::default()
        .plugin(tauri_plugin_shell::init())
        .manage(BackendProcess(Mutex::new(None)))
        .setup(|app| {
            let port = free_port();

            // Spawn the sidecar. `lkg-backend` is resolved from bundle.externalBin.
            let sidecar = app
                .shell()
                .sidecar("lkg-backend")
                .expect("sidecar `lkg-backend` is missing from the bundle")
                .env("LKG_PORT", port.to_string())
                .env("LKG_HOST", "127.0.0.1");

            let (mut events, child) = sidecar.spawn().expect("failed to start the backend");
            app.state::<BackendProcess>().0.lock().unwrap().replace(child);

            // Forward backend stdout/stderr into the Tauri log for debugging.
            tauri::async_runtime::spawn(async move {
                while let Some(event) = events.recv().await {
                    match event {
                        CommandEvent::Stdout(line) | CommandEvent::Stderr(line) => {
                            eprintln!("[backend] {}", String::from_utf8_lossy(&line));
                        }
                        CommandEvent::Terminated(status) => {
                            eprintln!("[backend] exited: {status:?}");
                            break;
                        }
                        _ => {}
                    }
                }
            });

            if !wait_for_backend(port, Duration::from_secs(30)) {
                eprintln!("[shell] backend did not become healthy on port {port} within 30s");
            }

            // Inject the backend URL before any frontend code runs.
            let init_script = format!(
                "window.__LKG_BACKEND__ = 'http://127.0.0.1:{port}';"
            );
            WebviewWindowBuilder::new(app, "main", WebviewUrl::default())
                .title("LastKnownGood")
                .inner_size(1360.0, 860.0)
                .min_inner_size(1080.0, 700.0)
                .initialization_script(&init_script)
                .build()?;

            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("error while building the LastKnownGood application")
        .run(|app_handle, event| {
            if let RunEvent::Exit = event {
                if let Some(child) = app_handle
                    .state::<BackendProcess>()
                    .0
                    .lock()
                    .unwrap()
                    .take()
                {
                    let _ = child.kill();
                }
            }
        });
}
