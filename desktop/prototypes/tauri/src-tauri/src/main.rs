use serde::Deserialize;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, Mutex};
use std::time::Duration;
use tauri::webview::WebviewWindowBuilder;
use tauri::{Manager, RunEvent, WebviewUrl};
use tauri_plugin_shell::process::{CommandChild, CommandEvent};
use tauri_plugin_shell::ShellExt;
use url::Url;

struct ServerProcess(Mutex<Option<CommandChild>>);

#[derive(Deserialize)]
struct ReadyMessage {
    event: String,
    url: String,
}

fn main() {
    let application = tauri::Builder::default()
        .plugin(tauri_plugin_shell::init())
        .setup(|app| {
            let sidecar = app
                .shell()
                .sidecar("plottwist-server")?
                .args(["--json-ready"]);
            let (mut events, child) = sidecar.spawn()?;
            app.manage(ServerProcess(Mutex::new(Some(child))));

            let handle = app.handle().clone();
            let ready = Arc::new(AtomicBool::new(false));
            let watchdog_handle = handle.clone();
            let watchdog_ready = Arc::clone(&ready);

            std::thread::spawn(move || {
                std::thread::sleep(Duration::from_secs(25));
                if !watchdog_ready.load(Ordering::Acquire) {
                    watchdog_handle.exit(1);
                }
            });

            tauri::async_runtime::spawn(async move {
                let mut stdout_buffer = Vec::<u8>::new();
                let mut window_created = false;

                while let Some(event) = events.recv().await {
                    match event {
                        CommandEvent::Stdout(bytes) => {
                            stdout_buffer.extend_from_slice(&bytes);

                            while let Some(newline) = stdout_buffer.iter().position(|byte| *byte == b'\\n') {
                                let line: Vec<u8> = stdout_buffer.drain(..=newline).collect();
                                let line = String::from_utf8_lossy(&line);
                                let Ok(message) = serde_json::from_str::<ReadyMessage>(line.trim()) else {
                                    continue;
                                };

                                if message.event == "ready" && !window_created {
                                    let url = match Url::parse(&message.url) {
                                        Ok(url) => url,
                                        Err(error) => {
                                            eprintln!("Invalid local server URL: {error}");
                                            handle.exit(1);
                                            return;
                                        }
                                    };
                                    ready.store(true, Ordering::Release);
                                    window_created = true;

                                    let window_handle = handle.clone();
                                    std::thread::spawn(move || {
                                        let result = WebviewWindowBuilder::new(
                                            &window_handle,
                                            "main",
                                            WebviewUrl::External(url),
                                        )
                                        .title("Plottwist")
                                        .inner_size(1180.0, 820.0)
                                        .min_inner_size(900.0, 640.0)
                                        .build();

                                        if let Err(error) = result {
                                            eprintln!("Failed to create Plottwist window: {error}");
                                            window_handle.exit(1);
                                        }
                                    });
                                }
                            }
                        }
                        CommandEvent::Stderr(bytes) => {
                            eprintln!("Plottwist server: {}", String::from_utf8_lossy(&bytes));
                        }
                        CommandEvent::Terminated(payload) => {
                            if !window_created {
                                eprintln!("Plottwist server exited before readiness: {payload:?}");
                            } else {
                                eprintln!("Plottwist server terminated: {payload:?}");
                            }
                            handle.exit(1);
                            break;
                        }
                        _ => {}
                    }
                }
            });

            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("failed to build Tauri prototype");

    application.run(|app_handle, event| {
        if matches!(event, RunEvent::Exit) {
            if let Some(server) = app_handle.try_state::<ServerProcess>() {
                if let Ok(mut child) = server.0.lock() {
                    if let Some(child) = child.take() {
                        let _ = child.kill();
                    }
                }
            }
        }
    });
}
