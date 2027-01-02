#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use serde::{Deserialize, Serialize};
use std::{
    env,
    fs::{create_dir_all, OpenOptions},
    io::{Read, Write},
    net::{SocketAddr, TcpStream},
    path::{Path, PathBuf},
    sync::{
        atomic::{AtomicBool, Ordering},
        mpsc::{self, Receiver},
        Arc, Mutex,
    },
    thread,
    time::{Duration, SystemTime, UNIX_EPOCH},
};
use tauri::{AppHandle, Listener, Manager, RunEvent};
use tauri_plugin_shell::{
    process::{CommandChild, CommandEvent},
    ShellExt,
};
use url::Url;

struct ServerProcess(Mutex<Option<CommandChild>>);

#[derive(Deserialize)]
struct SidecarMessage {
    event: String,
    message: Option<String>,
    url: Option<String>,
    health_url: Option<String>,
}

#[derive(Clone, Serialize)]
struct StartupUpdate {
    status: String,
    message: String,
    log_path: String,
    error: bool,
}

fn data_root() -> PathBuf {
    let root = env::var_os("LOCALAPPDATA")
        .map(PathBuf::from)
        .unwrap_or_else(env::temp_dir);
    root.join("Plottwist").join("ShellPrototype")
}

fn log_message(path: &Path, message: &str) {
    if let Some(parent) = path.parent() {
        let _ = create_dir_all(parent);
    }
    if let Ok(mut file) = OpenOptions::new().create(true).append(true).open(path) {
        let timestamp = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap_or_default()
            .as_secs();
        let _ = writeln!(file, "[{timestamp}] {message}");
    }
}

fn publish_status(
    handle: &AppHandle,
    log_path: &Path,
    status: &str,
    message: &str,
    error: bool,
) {
    log_message(log_path, &format!("{status}: {message}"));
    let update = StartupUpdate {
        status: status.to_owned(),
        message: message.to_owned(),
        log_path: log_path.to_string_lossy().into_owned(),
        error,
    };
    if let Some(window) = handle.get_webview_window("main") {
        if let Ok(payload) = serde_json::to_string(&update) {
            let script = format!(
                "window.__plottwistStartupUpdate = {payload}; window.setStartupState?.({payload});"
            );
            let _ = window.eval(script);
        }
    }
}

fn show_runtime_failure(window: &tauri::WebviewWindow, log_path: &Path, message: &str) {
    let message = serde_json::to_string(message).unwrap_or_else(|_| "\"The local server stopped.\"".into());
    let log_path = serde_json::to_string(&log_path.to_string_lossy().to_string())
        .unwrap_or_else(|_| "\"log path unavailable\"".into());
    let script = format!(
        r#"(() => {{
            const id = "plottwist-desktop-runtime-failure";
            if (document.getElementById(id)) return;
            const overlay = document.createElement("div");
            overlay.id = id;
            overlay.style.cssText = "position:fixed;inset:0;z-index:2147483647;background:#fafaf8;color:#222a24;padding:48px;font:16px/1.6 Segoe UI,Arial,sans-serif;overflow:auto";
            const heading = document.createElement("h1");
            heading.textContent = "The local Plottwist service stopped";
            heading.style.cssText = "font-size:24px;font-weight:600;margin:0 0 16px";
            const detail = document.createElement("p");
            detail.textContent = {message};
            const instruction = document.createElement("p");
            instruction.textContent = "Close Plottwist, inspect the diagnostic log, then start the application again.";
            const path = document.createElement("code");
            path.textContent = {log_path};
            path.style.cssText = "display:block;overflow-wrap:anywhere;margin-top:18px";
            overlay.append(heading, detail, instruction, path);
            document.documentElement.appendChild(overlay);
        }})();"#
    );
    let _ = window.eval(&script);
}

fn validate_local_url(raw: &str, expected_path: &str) -> Result<Url, String> {
    let url = Url::parse(raw).map_err(|error| format!("Invalid sidecar URL: {error}"))?;
    if url.scheme() != "http"
        || url.host_str() != Some("127.0.0.1")
        || url.port().is_none()
        || url.path() != expected_path
        || url.query().is_some()
        || url.fragment().is_some()
        || !url.username().is_empty()
        || url.password().is_some()
    {
        return Err(format!("Rejected non-local or unexpected sidecar URL: {raw}"));
    }
    Ok(url)
}

fn check_health(url: &Url) -> Result<(), String> {
    let port = url.port().ok_or_else(|| "Health URL has no port.".to_owned())?;
    let address = SocketAddr::from(([127, 0, 0, 1], port));
    let mut stream = TcpStream::connect_timeout(&address, Duration::from_secs(2))
        .map_err(|error| format!("Could not connect to local health endpoint: {error}"))?;
    stream
        .set_read_timeout(Some(Duration::from_secs(2)))
        .map_err(|error| format!("Could not set health-check timeout: {error}"))?;
    let request = format!(
        "GET {} HTTP/1.0\r\nHost: 127.0.0.1\r\nConnection: close\r\n\r\n",
        url.path()
    );
    stream
        .write_all(request.as_bytes())
        .map_err(|error| format!("Could not request local health endpoint: {error}"))?;

    let mut response = String::new();
    stream
        .read_to_string(&mut response)
        .map_err(|error| format!("Could not read local health response: {error}"))?;
    let (headers, body) = response
        .split_once("\r\n\r\n")
        .ok_or_else(|| "Local health endpoint returned an invalid HTTP response.".to_owned())?;
    let status = headers.lines().next().unwrap_or_default();
    if !(status.starts_with("HTTP/1.0 200") || status.starts_with("HTTP/1.1 200"))
        || !body.contains(r#"{"status":"ready"}"#)
    {
        return Err(format!("Local health endpoint is not ready: {status}"));
    }
    Ok(())
}

fn wait_for_health(url: &Url) -> Result<(), String> {
    let deadline = std::time::Instant::now() + Duration::from_secs(20);
    let mut last_error = "Health endpoint did not respond.".to_owned();
    while std::time::Instant::now() < deadline {
        match check_health(url) {
            Ok(()) => return Ok(()),
            Err(error) => last_error = error,
        }
        thread::sleep(Duration::from_millis(250));
    }
    Err(last_error)
}

fn parse_sidecar_message(line: &str) -> Result<SidecarMessage, serde_json::Error> {
    serde_json::from_str(line)
}

fn handle_stdout_line(
    line: &[u8],
    handle: &AppHandle,
    log_path: &Path,
    ready_received: &Arc<AtomicBool>,
    startup_complete: &Arc<AtomicBool>,
    intro_complete: &Arc<Mutex<Receiver<()>>>,
) {
    let text = String::from_utf8_lossy(line).trim().to_owned();
    if text.is_empty() {
        return;
    }

    let message = match parse_sidecar_message(&text) {
        Ok(message) => message,
        Err(_) => {
            log_message(log_path, &format!("SIDECAR stdout: {text}"));
            return;
        }
    };

    match message.event.as_str() {
        "starting" => publish_status(
            handle,
            log_path,
            "Preparing local application",
            message.message.as_deref().unwrap_or("Initializing the local database."),
            false,
        ),
        "ready" => {
            if ready_received.swap(true, Ordering::AcqRel) {
                return;
            }
            let Some(raw_url) = message.url else {
                publish_status(handle, log_path, "Startup failed", "The server did not provide an application URL.", true);
                return;
            };
            let Some(raw_health_url) = message.health_url else {
                publish_status(handle, log_path, "Startup failed", "The server did not provide a health-check URL.", true);
                return;
            };

            let handle = handle.clone();
            let log_path = log_path.to_path_buf();
            let startup_complete = Arc::clone(startup_complete);
            let intro_complete = Arc::clone(intro_complete);
            thread::spawn(move || {
                publish_status(
                    &handle,
                    &log_path,
                    "Checking local application",
                    "Verifying the loopback server before opening Plottwist.",
                    false,
                );
                let result = (|| -> Result<(), String> {
                    let app_url = validate_local_url(&raw_url, "/workspace/")?;
                    let health_url = validate_local_url(&raw_health_url, "/__desktop_health__")?;
                    if app_url.port() != health_url.port() {
                        return Err("Application and health URLs use different local ports.".to_owned());
                    }
                    wait_for_health(&health_url)?;
                    // Wait for the startup page's morph handoff and normal content reveal
                    // before navigating to the local workspace.
                    let intro_signal = intro_complete
                        .lock()
                        .map_err(|_| "The startup animation signal is unavailable.".to_owned())?
                        .recv_timeout(Duration::from_secs(12));
                    if intro_signal.is_err() {
                        log_message(
                            &log_path,
                            "Startup intro completion signal was not received; continuing after timeout.",
                        );
                    }
                    let window = handle
                        .get_webview_window("main")
                        .ok_or_else(|| "The Plottwist startup window is unavailable.".to_owned())?;
                    window
                        .navigate(app_url)
                        .map_err(|error| format!("Could not open the local Plottwist page: {error}"))?;
                    Ok(())
                })();

                match result {
                    Ok(()) => {
                        startup_complete.store(true, Ordering::Release);
                        publish_status(
                            &handle,
                            &log_path,
                            "Plottwist ready",
                            "The local application server is running.",
                            false,
                        );
                    }
                    Err(error) => publish_status(
                        &handle,
                        &log_path,
                        "Startup failed",
                        &error,
                        true,
                    ),
                }
            });
        }
        other => log_message(log_path, &format!("Unknown sidecar event {other}: {text}")),
    }
}

#[cfg(windows)]
#[link(name = "user32")]
unsafe extern "system" {
    fn MessageBoxW(
        window: *mut std::ffi::c_void,
        text: *const u16,
        caption: *const u16,
        kind: u32,
    ) -> i32;
}

fn report_window_creation_failure(error: &str) {
    let log_path = data_root().join("logs").join("desktop.log");
    log_message(
        &log_path,
        &format!("TAURI WEBVIEW CREATION FAILED: {error}"),
    );
    let message = format!(
        "Plottwist could not create its desktop window.\n\n{error}\n\nDiagnostic log: {}",
        log_path.display()
    );

    #[cfg(windows)]
    {
        let text = message.encode_utf16().chain(std::iter::once(0)).collect::<Vec<_>>();
        let caption = "Plottwist startup error"
            .encode_utf16()
            .chain(std::iter::once(0))
            .collect::<Vec<_>>();
        unsafe {
            MessageBoxW(
                std::ptr::null_mut(),
                text.as_ptr(),
                caption.as_ptr(),
                0x10,
            );
        }
    }

    #[cfg(not(windows))]
    eprintln!("{message}");
}

fn main() {
    let exiting = Arc::new(AtomicBool::new(false));
    let exiting_for_setup = Arc::clone(&exiting);

    let application = tauri::Builder::default()
        .plugin(tauri_plugin_shell::init())
        .setup(move |app| {
            let handle = app.handle().clone();
            let (intro_sender, intro_receiver) = mpsc::channel();
            let _intro_listener = app.listen("plottwist-startup-intro-complete", move |_| {
                let _ = intro_sender.send(());
            });
            let intro_complete = Arc::new(Mutex::new(intro_receiver));
            if app.get_webview_window("main").is_none() {
                return Err("The configured Plottwist startup window was not created.".into());
            }
            // Reuse the Plottwist icon resource embedded in the Windows executable.
            // Windows uses this native window icon for the window chrome and taskbar.
            let window = app
                .get_webview_window("main")
                .ok_or("The configured Plottwist startup window was not created.")?;
            #[cfg(windows)]
            window.set_icon(tauri::image::Image::from_app_icon_resource(128)?)?;
            let data_dir = data_root();
            let log_path = data_dir.join("logs").join("desktop.log");
            if let Err(error) = create_dir_all(&data_dir) {
                publish_status(
                    &handle,
                    &log_path,
                    "Startup failed",
                    &format!("Could not create the local application data directory: {error}"),
                    true,
                );
                return Ok(());
            }
            publish_status(
                &handle,
                &log_path,
                "Starting Plottwist",
                "Starting the local application service. First launch may take longer while the database is initialized.",
                false,
            );

            let sidecar = match app.shell().sidecar("plottwist-server") {
                Ok(command) => command
                    .args(["--json-ready"])
                    .env(
                        "PLOTTWIST_PROTOTYPE_DATA_DIR",
                        data_dir.to_string_lossy().to_string(),
                    )
                    .set_process_group(true)
                    .kill_on_drop(true),
                Err(error) => {
                    publish_status(
                        &handle,
                        &log_path,
                        "Startup failed",
                        &format!("Could not locate the packaged local server: {error}"),
                        true,
                    );
                    return Ok(());
                }
            };

            let (mut events, child) = match sidecar.spawn() {
                Ok(result) => result,
                Err(error) => {
                    publish_status(
                        &handle,
                        &log_path,
                        "Startup failed",
                        &format!("Could not start the packaged local server: {error}"),
                        true,
                    );
                    return Ok(());
                }
            };
            app.manage(ServerProcess(Mutex::new(Some(child))));

            let startup_complete = Arc::new(AtomicBool::new(false));
            let ready_received = Arc::new(AtomicBool::new(false));

            let watchdog_handle = handle.clone();
            let watchdog_log = log_path.clone();
            let watchdog_complete = Arc::clone(&startup_complete);
            let watchdog_exiting = Arc::clone(&exiting_for_setup);
            thread::spawn(move || {
                thread::sleep(Duration::from_secs(180));
                if !watchdog_complete.load(Ordering::Acquire)
                    && !watchdog_exiting.load(Ordering::Acquire)
                {
                    publish_status(
                        &watchdog_handle,
                        &watchdog_log,
                        "Startup is taking longer than expected",
                        "The local server has not become ready after three minutes. It may still be initializing. If it does not recover, close Plottwist and inspect the diagnostic log.",
                        true,
                    );
                }
            });

            let event_handle = handle.clone();
            let event_log = log_path.clone();
            let event_ready = Arc::clone(&ready_received);
            let event_complete = Arc::clone(&startup_complete);
            let event_intro_complete = Arc::clone(&intro_complete);
            let event_exiting = Arc::clone(&exiting_for_setup);
            tauri::async_runtime::spawn(async move {
                let mut stdout_buffer = Vec::<u8>::new();
                let mut terminated = false;
                while let Some(event) = events.recv().await {
                    match event {
                        CommandEvent::Stdout(bytes) => {
                            stdout_buffer.extend_from_slice(&bytes);
                            while let Some(newline) =
                                stdout_buffer.iter().position(|byte| *byte == b'\n' || *byte == b'\r')
                            {
                                let line: Vec<u8> = stdout_buffer.drain(..=newline).collect();
                                handle_stdout_line(
                                    &line,
                                    &event_handle,
                                    &event_log,
                                    &event_ready,
                                    &event_complete,
                                    &event_intro_complete,
                                );
                            }
                            if stdout_buffer.len() > 65_536 {
                                log_message(&event_log, "Discarded oversized unterminated sidecar stdout message.");
                                stdout_buffer.clear();
                            }
                        }
                        CommandEvent::Stderr(bytes) => {
                            let message = String::from_utf8_lossy(&bytes);
                            log_message(&event_log, &format!("SIDECAR stderr: {}", message.trim()));
                        }
                        CommandEvent::Error(error) => {
                            log_message(&event_log, &format!("SIDECAR process error: {error}"));
                            if !event_complete.load(Ordering::Acquire)
                                && !event_exiting.load(Ordering::Acquire)
                            {
                                publish_status(
                                    &event_handle,
                                    &event_log,
                                    "Local server error",
                                    &format!("The local server reported a process error: {error}"),
                                    true,
                                );
                            }
                        }
                        CommandEvent::Terminated(payload) => {
                            terminated = true;
                            log_message(&event_log, &format!("SIDECAR terminated: {payload:?}"));
                            if !event_exiting.load(Ordering::Acquire) {
                                if event_complete.load(Ordering::Acquire) {
                                    if let Some(window) = event_handle.get_webview_window("main") {
                                        show_runtime_failure(
                                            &window,
                                            &event_log,
                                            "The local server process exited unexpectedly.",
                                        );
                                    }
                                } else {
                                    publish_status(
                                        &event_handle,
                                        &event_log,
                                        "Startup failed",
                                        "The local server exited before Plottwist became ready. Review the diagnostic log for the server error.",
                                        true,
                                    );
                                }
                            }
                            break;
                        }
                        _ => {}
                    }
                }

                if !terminated
                    && !event_complete.load(Ordering::Acquire)
                    && !event_exiting.load(Ordering::Acquire)
                {
                    publish_status(
                        &event_handle,
                        &event_log,
                        "Startup failed",
                        "The local server output stream closed before readiness was confirmed.",
                        true,
                    );
                } else if !stdout_buffer.is_empty() {
                    handle_stdout_line(
                        &stdout_buffer,
                        &event_handle,
                        &event_log,
                        &event_ready,
                        &event_complete,
                        &event_intro_complete,
                    );
                }
            });

            Ok(())
        })
        .build(tauri::generate_context!());

    let application = match application {
        Ok(application) => application,
        Err(error) => {
            report_window_creation_failure(&error.to_string());
            return;
        }
    };

    application.run(move |app_handle, event| {
        if matches!(event, RunEvent::Exit) {
            exiting.store(true, Ordering::Release);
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

#[cfg(test)]
mod tests {
    use super::{check_health, parse_sidecar_message, validate_local_url};
    use std::{
        io::{Read, Write},
        net::TcpListener,
        thread,
    };
    use url::Url;

    #[test]
    fn accepts_only_expected_loopback_urls() {
        assert!(validate_local_url("http://127.0.0.1:4312/workspace/", "/workspace/").is_ok());
        assert!(validate_local_url(
            "http://127.0.0.1:4312/__desktop_health__",
            "/__desktop_health__"
        )
        .is_ok());
    }

    #[test]
    fn rejects_external_hosts_and_unexpected_paths() {
        assert!(validate_local_url("http://example.com:4312/workspace/", "/workspace/").is_err());
        assert!(validate_local_url("http://localhost:4312/workspace/", "/workspace/").is_err());
        assert!(validate_local_url("http://127.0.0.1:4312/about/", "/workspace/").is_err());
        assert!(validate_local_url("https://127.0.0.1:4312/workspace/", "/workspace/").is_err());
    }

    #[test]
    fn parses_starting_and_ready_messages() {
        let starting = parse_sidecar_message(
            r#"{"event":"starting","message":"Applying migrations"}"#,
        )
        .unwrap();
        assert_eq!(starting.event, "starting");
        assert_eq!(starting.message.as_deref(), Some("Applying migrations"));
        assert!(starting.url.is_none());

        let ready = parse_sidecar_message(
            r#"{"event":"ready","url":"http://127.0.0.1:4312/workspace/","health_url":"http://127.0.0.1:4312/__desktop_health__"}"#,
        )
        .unwrap();
        assert_eq!(ready.event, "ready");
        assert!(ready.url.is_some());
        assert!(ready.health_url.is_some());
    }

    #[test]
    fn rejects_malformed_sidecar_messages() {
        assert!(parse_sidecar_message(r#"{"event":"ready""#).is_err());
    }

    fn health_url_with_response(status: &str, body: &str) -> Url {
        let listener = TcpListener::bind("127.0.0.1:0").unwrap();
        let port = listener.local_addr().unwrap().port();
        let status = status.to_owned();
        let body = body.to_owned();

        thread::spawn(move || {
            let (mut stream, _) = listener.accept().unwrap();
            let mut request = [0_u8; 512];
            let _ = stream.read(&mut request);
            let response = format!(
                "HTTP/1.0 {status}\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{body}",
                body.len()
            );
            let _ = stream.write_all(response.as_bytes());
        });

        Url::parse(&format!("http://127.0.0.1:{port}/__desktop_health__")).unwrap()
    }

    #[test]
    fn health_check_requires_success_status_and_ready_payload() {
        let healthy = health_url_with_response("200 OK", r#"{"status":"ready"}"#);
        assert!(check_health(&healthy).is_ok());

        let unavailable = health_url_with_response("503 Service Unavailable", r#"{"status":"ready"}"#);
        assert!(check_health(&unavailable).is_err());

        let incorrect_payload = health_url_with_response("200 OK", r#"{"status":"starting"}"#);
        assert!(check_health(&incorrect_payload).is_err());
    }
}
