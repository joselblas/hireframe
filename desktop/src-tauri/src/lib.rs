use serde::Deserialize;
use std::io::{BufRead, BufReader};
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};
use std::sync::{Arc, Mutex};
use tauri::{webview::NewWindowResponse, Manager, RunEvent, WebviewUrl, WebviewWindowBuilder};
use tauri_plugin_dialog::{DialogExt, MessageDialogButtons, MessageDialogKind};
use tauri_plugin_opener::OpenerExt;
use tauri_plugin_updater::UpdaterExt;
use url::Url;

#[cfg(target_os = "windows")]
use std::os::windows::process::CommandExt;

struct BackendState(Mutex<Option<Child>>);

#[derive(Deserialize)]
struct ReadyPayload {
    url: String,
    #[allow(dead_code)]
    port: u16,
    #[allow(dead_code)]
    data: String,
}

fn find_repo_dir(app: &tauri::AppHandle) -> Result<PathBuf, String> {
    if let Ok(res_dir) = app.path().resource_dir() {
        let bundled = res_dir.join("repo");
        if bundled.join("scripts").join("serve.py").is_file() {
            return Ok(bundled);
        }
    }

    // Dev fallback: walk up from manifest dir or current dir
    let candidates = [
        PathBuf::from(env!("CARGO_MANIFEST_DIR")),
        std::env::current_dir().unwrap_or_default(),
    ];
    for start in candidates {
        let mut cur: Option<&Path> = Some(start.as_path());
        while let Some(dir) = cur {
            if dir.join("scripts").join("serve.py").is_file() {
                return Ok(dir.to_path_buf());
            }
            cur = dir.parent();
        }
    }

    Err("Could not locate Hireframe scripts/serve.py.".to_string())
}

fn spawn_serve(repo_dir: &Path) -> Result<Child, String> {
    let serve_py = repo_dir.join("scripts").join("serve.py");

    #[cfg(target_os = "windows")]
    let candidates: Vec<(&str, Vec<&str>)> = vec![
        ("py", vec!["-3"]),
        ("python", vec![]),
        ("python3", vec![]),
    ];

    #[cfg(not(target_os = "windows"))]
    let candidates: Vec<(&str, Vec<&str>)> = vec![
        ("/opt/homebrew/bin/python3", vec![]),
        ("/usr/local/bin/python3", vec![]),
        ("/usr/bin/python3", vec![]),
        ("python3", vec![]),
        ("python", vec![]),
    ];

    let mut last_err = String::from("No Python 3 interpreter found.");
    for (bin, pre_args) in candidates {
        let mut cmd = Command::new(bin);
        for a in pre_args {
            cmd.arg(a);
        }
        cmd.arg(&serve_py)
            .arg("--no-open")
            .arg("--ready-json")
            .arg("--ensure-data")
            .arg("--repo")
            .arg(repo_dir)
            .env("PYTHONUNBUFFERED", "1")
            .stdout(Stdio::piped())
            .stderr(Stdio::piped());

        #[cfg(target_os = "windows")]
        cmd.creation_flags(0x08000000); // CREATE_NO_WINDOW

        match cmd.spawn() {
            Ok(child) => return Ok(child),
            Err(e) => {
                last_err = format!("{bin}: {e}");
            }
        }
    }

    Err(format!(
        "Failed to start Python backend ({last_err}). Please install Python 3."
    ))
}

fn is_internal_url(url: &Url) -> bool {
    match url.scheme() {
        "about" | "tauri" => true,
        "http" | "https" => matches!(
            url.host_str(),
            Some("127.0.0.1") | Some("localhost") | Some("tauri.localhost")
        ),
        _ => false,
    }
}

fn show_error(window: &tauri::WebviewWindow, msg: &str) {
    let escaped = serde_json::to_string(msg).unwrap_or_else(|_| "\"Backend failed to start\"".into());
    let _ = window.eval(format!("window.__hireframeError && window.__hireframeError({escaped});"));
}

fn has_updater_pubkey(app: &tauri::AppHandle) -> bool {
    app.config()
        .plugins
        .0
        .get("updater")
        .and_then(|v| v.get("pubkey"))
        .and_then(|v| v.as_str())
        .map(|s| !s.trim().is_empty())
        .unwrap_or(false)
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .plugin(tauri_plugin_opener::init())
        .plugin(tauri_plugin_updater::Builder::new().build())
        .plugin(tauri_plugin_dialog::init())
        .manage(BackendState(Mutex::new(None)))
        .setup(|app| {
            let handle = app.handle().clone();
            let nav_handle = handle.clone();
            let new_win_handle = handle.clone();
            let window = WebviewWindowBuilder::new(app, "main", WebviewUrl::App("index.html".into()))
                .title("Hireframe")
                .inner_size(1280.0, 840.0)
                .min_inner_size(900.0, 600.0)
                .resizable(true)
                .on_navigation(move |url| {
                    if is_internal_url(&url) {
                        true
                    } else {
                        let _ = nav_handle.opener().open_url(url.as_str(), None::<&str>);
                        false
                    }
                })
                .on_new_window(move |url, _features| {
                    if matches!(url.scheme(), "http" | "https") {
                        let _ = new_win_handle.opener().open_url(url.as_str(), None::<&str>);
                    }
                    NewWindowResponse::Deny
                })
                .build()?;

            // Optional background update check (only when a signing pubkey is configured)
            if has_updater_pubkey(&handle) {
                let upd_handle = handle.clone();
                tauri::async_runtime::spawn(async move {
                    if let Ok(updater) = upd_handle.updater() {
                        if let Ok(Some(update)) = updater.check().await {
                            let ver = update.version.clone();
                            let dlg_handle = upd_handle.clone();
                            let confirmed = tauri::async_runtime::spawn_blocking(move || {
                                dlg_handle
                                    .dialog()
                                    .message(format!(
                                        "Hireframe {ver} is available. Download and install it now?"
                                    ))
                                    .title("Update available")
                                    .kind(MessageDialogKind::Info)
                                    .buttons(MessageDialogButtons::OkCancelCustom(
                                        "Update now".into(),
                                        "Later".into(),
                                    ))
                                    .blocking_show()
                            })
                            .await
                            .unwrap_or(false);

                            if confirmed && update.download_and_install(|_, _| {}, || {}).await.is_ok() {
                                let state = upd_handle.state::<BackendState>();
                                if let Ok(mut guard) = state.0.lock() {
                                    if let Some(mut child) = guard.take() {
                                        let _ = child.kill();
                                        let _ = child.wait();
                                    }
                                };
                                upd_handle.restart();
                            }
                        }
                    }
                });
            }

            let repo_dir = match find_repo_dir(&handle) {
                Ok(p) => p,
                Err(e) => {
                    show_error(&window, &e);
                    return Ok(());
                }
            };

            let mut child = match spawn_serve(&repo_dir) {
                Ok(c) => c,
                Err(e) => {
                    show_error(&window, &e);
                    return Ok(());
                }
            };

            let stdout = child.stdout.take();
            let stderr = child.stderr.take();

            {
                let state = handle.state::<BackendState>();
                *state.0.lock().unwrap() = Some(child);
            }

            let stderr_buf = Arc::new(Mutex::new(String::new()));
            if let Some(err) = stderr {
                let stderr_buf_clone = Arc::clone(&stderr_buf);
                std::thread::spawn(move || {
                    let reader = BufReader::new(err);
                    for line in reader.lines().map_while(Result::ok) {
                        if let Ok(mut buf) = stderr_buf_clone.lock() {
                            if buf.len() < 4000 {
                                buf.push_str(&line);
                                buf.push('\n');
                            }
                        }
                    }
                });
            }

            let win_clone = window.clone();
            std::thread::spawn(move || {
                let mut navigated = false;
                if let Some(out) = stdout {
                    let reader = BufReader::new(out);
                    for line in reader.lines().map_while(Result::ok) {
                        if let Some(json_str) = line.strip_prefix("HIREFRAME_READY ") {
                            if let Ok(payload) = serde_json::from_str::<ReadyPayload>(json_str) {
                                if let Ok(parsed) = Url::parse(&payload.url) {
                                    let _ = win_clone.navigate(parsed);
                                    navigated = true;
                                    break;
                                }
                            }
                        }
                    }
                }
                if !navigated {
                    let err_text = stderr_buf
                        .lock()
                        .map(|s| s.trim().to_string())
                        .unwrap_or_default();
                    let msg = if err_text.is_empty() {
                        "Hireframe backend exited before becoming ready.".to_string()
                    } else {
                        err_text
                    };
                    show_error(&win_clone, &msg);
                }
            });

            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("error while building hireframe desktop")
        .run(|app_handle, event| {
            if let RunEvent::Exit = event {
                let state = app_handle.state::<BackendState>();
                if let Ok(mut guard) = state.0.lock() {
                    if let Some(mut child) = guard.take() {
                        let _ = child.kill();
                        let _ = child.wait();
                    }
                };
            }
        });
}
