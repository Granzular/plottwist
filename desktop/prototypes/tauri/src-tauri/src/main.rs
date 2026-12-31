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
                while let Some(event) = events.recv().await {
                    match event {
                        CommandEvent::Stdout(bytes) => {
                            let line = String::from_utf8_lossy(&bytes);
                            if let Ok(message) =
                                serde_json::from_str::<ReadyMessage>(line.trim())
                            {
                                if message.event == "ready" {
                                    let url = match Url::parse(&message.url) {
                                        Ok(url) => url,
                                        Err(_) => {
                                            handle.exit(1);
                                            break;
                                        }
                                    };
                                    ready.store(true, Ordering::Release);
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

                                        if result.is_err() {
                                            window_handle.exit(1);
                                        }
                                    });
                                    break;
                                }
                            }
                        }
                        CommandEvent::Stderr(bytes) => {
                            eprintln!("{}", String::from_utf8_lossy(&bytes));
                        }
                        CommandEvent::Terminated(_) => {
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
