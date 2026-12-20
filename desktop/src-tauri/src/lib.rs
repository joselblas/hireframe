use serde::{Deserialize, Serialize};
use std::io::{BufRead, BufReader};
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};
use std::sync::atomic::{AtomicBool, AtomicU16, Ordering};
use std::sync::{Arc, Mutex};
use std::time::{SystemTime, UNIX_EPOCH};
#[cfg(not(target_os = "macos"))]
use tauri::menu::SubmenuBuilder;
use tauri::menu::{Menu, MenuItem};
use tauri::{webview::NewWindowResponse, Manager, RunEvent, WebviewUrl, WebviewWindowBuilder};
use tauri_plugin_dialog::{DialogExt, MessageDialogButtons, MessageDialogKind};
use tauri_plugin_notification::NotificationExt;
use tauri_plugin_opener::OpenerExt;
use tauri_plugin_updater::UpdaterExt;
use url::Url;

#[cfg(target_os = "windows")]
use std::os::windows::process::CommandExt;

struct BackendState(Mutex<Option<Child>>);

struct BackendPort(AtomicU16);

struct AtomicResetGuard<'a>(&'a AtomicBool);

impl<'a> AtomicResetGuard<'a> {
    fn try_acquire(flag: &'a AtomicBool) -> Option<Self> {
        flag.compare_exchange(false, true, Ordering::SeqCst, Ordering::SeqCst)
            .ok()
            .map(|_| Self(flag))
    }
}

impl Drop for AtomicResetGuard<'_> {
    fn drop(&mut self) {
        self.0.store(false, Ordering::SeqCst);
    }
}

#[derive(Clone, Debug, Serialize, PartialEq, Eq)]
struct UpdateStatusPayload {
    installed_version: String,
    state: String,
    available_version: Option<String>,
    last_checked: Option<String>,
    error: Option<String>,
}

struct UpdaterState {
    checking: AtomicBool,
    installing: AtomicBool,
    status: Mutex<UpdateStatusPayload>,
}

impl UpdaterState {
    fn new(installed_version: String) -> Self {
        Self {
            checking: AtomicBool::new(false),
            installing: AtomicBool::new(false),
            status: Mutex::new(UpdateStatusPayload {
                installed_version,
                state: "idle".to_string(),
                available_version: None,
                last_checked: None,
                error: None,
            }),
        }
    }

    fn snapshot(&self) -> UpdateStatusPayload {
        self.status
            .lock()
            .map(|s| s.clone())
            .unwrap_or_else(|_| UpdateStatusPayload {
                installed_version: env!("CARGO_PKG_VERSION").to_string(),
                state: "error".to_string(),
                available_version: None,
                last_checked: None,
                error: Some("Updater state lock poisoned.".to_string()),
            })
    }

    fn set_status(&self, state: &str, available_version: Option<String>, last_checked: Option<String>, error: Option<String>) -> UpdateStatusPayload {
        let mut guard = self.status.lock().unwrap_or_else(|e| e.into_inner());
        guard.state = state.to_string();
        guard.available_version = available_version;
        if last_checked.is_some() {
            guard.last_checked = last_checked;
        }
        guard.error = error;
        guard.clone()
    }
}

#[derive(Copy, Clone, PartialEq, Eq)]
enum CheckMode {
    StartupSilent,
    MenuDialog,
    SettingsCommand,
}

fn utc_timestamp_now() -> String {
    let secs = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_secs())
        .unwrap_or(0);
    format!("unix:{secs}")
}

#[derive(Deserialize)]
struct ReadyPayload {
    url: String,
    #[allow(dead_code)]
    port: u16,
    #[allow(dead_code)]
    data: String,
}

fn drain_stdout<R: BufRead, F: FnMut(ReadyPayload)>(mut reader: R, mut on_ready: F) -> bool {
    let mut navigated = false;
    let mut buf = Vec::new();
    loop {
        buf.clear();
        match reader.read_until(b'\n', &mut buf) {
            Ok(0) => break,
            Ok(_) => {
                if !navigated {
                    let line = String::from_utf8_lossy(&buf);
                    let trimmed = line.trim_end_matches(&['\r', '\n'][..]);
                    if let Some(json_str) = trimmed.strip_prefix("HIREFRAME_READY ") {
                        if let Ok(payload) = serde_json::from_str::<ReadyPayload>(json_str) {
                            on_ready(payload);
                            navigated = true;
                        }
                    }
                }
            }
            Err(_) => break,
        }
    }
    navigated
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

#[cfg(not(target_os = "windows"))]
fn enriched_unix_path() -> String {
    let current = std::env::var("PATH").unwrap_or_default();
    let mut parts: Vec<String> = current
        .split(':')
        .filter(|s| !s.is_empty())
        .map(|s| s.to_string())
        .collect();
    let mut candidates: Vec<String> = vec![
        "/opt/homebrew/bin".to_string(),
        "/opt/homebrew/sbin".to_string(),
        "/usr/local/bin".to_string(),
    ];
    if let Ok(home) = std::env::var("HOME") {
        if !home.is_empty() {
            candidates.push(format!("{home}/.local/bin"));
            candidates.push(format!("{home}/.npm-global/bin"));
            candidates.push(format!("{home}/.cargo/bin"));
        }
    }
    for dir in candidates {
        if !parts.iter().any(|p| p == &dir) && Path::new(&dir).is_dir() {
            parts.push(dir);
        }
    }
    parts.join(":")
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
            .env("HIREFRAME_APP_VERSION", env!("CARGO_PKG_VERSION"))
            .stdout(Stdio::piped())
            .stderr(Stdio::piped());

        #[cfg(not(target_os = "windows"))]
        cmd.env("PATH", enriched_unix_path());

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

fn is_authorized_app_url(url: &Url, allowed_port: u16) -> bool {
    allowed_port != 0
        && url.scheme() == "http"
        && url.host_str() == Some("127.0.0.1")
        && url.port() == Some(allowed_port)
        && (url.path() == "/app" || url.path().starts_with("/app/"))
}

fn is_internal_url(url: &Url, allowed_port: u16) -> bool {
    match url.scheme() {
        "about" | "tauri" => true,
        "http" | "https" if url.host_str() == Some("tauri.localhost") => true,
        _ => is_authorized_app_url(url, allowed_port),
    }
}

fn verify_command_origin(window: &tauri::WebviewWindow, app: &tauri::AppHandle) -> Result<(), String> {
    let allowed_port = app.state::<BackendPort>().0.load(Ordering::SeqCst);
    let url = window
        .url()
        .map_err(|_| "Could not verify invoking window origin.".to_string())?;
    if is_authorized_app_url(&url, allowed_port) {
        Ok(())
    } else {
        Err("Updater commands are only available from the Hireframe application.".to_string())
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

async fn confirm_and_install(app: &tauri::AppHandle, update: tauri_plugin_updater::Update) -> Result<bool, String> {
    let upd_state = app.state::<UpdaterState>();
    let _install_guard = AtomicResetGuard::try_acquire(&upd_state.installing)
        .ok_or_else(|| "An update installation is already in progress.".to_string())?;

    let ver = update.version.clone();
    let dlg_handle = app.clone();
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

    if !confirmed {
        return Ok(false);
    }

    match update.download_and_install(|_, _| {}, || {}).await {
        Ok(()) => {
            let state = app.state::<BackendState>();
            if let Ok(mut guard) = state.0.lock() {
                if let Some(mut child) = guard.take() {
                    let _ = child.kill();
                    let _ = child.wait();
                }
            };
            app.restart();
        }
        Err(e) => Err(e.to_string()),
    }
}

async fn perform_update_check(app: tauri::AppHandle, mode: CheckMode) -> UpdateStatusPayload {
    let upd_state = app.state::<UpdaterState>();
    let Some(check_guard) = AtomicResetGuard::try_acquire(&upd_state.checking) else {
        return upd_state.snapshot();
    };

    let installed = app.package_info().version.to_string();
    let mut pending_update: Option<(String, tauri_plugin_updater::Update)> = None;
    let result: UpdateStatusPayload = if !has_updater_pubkey(&app) {
        let snap = upd_state.set_status(
            "unavailable",
            None,
            Some(utc_timestamp_now()),
            Some("Update signing public key is not configured.".to_string()),
        );
        if mode == CheckMode::MenuDialog {
            let dlg = app.clone();
            let _ = tauri::async_runtime::spawn_blocking(move || {
                dlg.dialog()
                    .message("Update checking is not configured in this build.")
                    .title("Updates unavailable")
                    .kind(MessageDialogKind::Warning)
                    .blocking_show();
            })
            .await;
        }
        snap
    } else {
        match app.updater() {
            Ok(updater) => match updater.check().await {
                Ok(Some(update)) => {
                    let ver = update.version.clone();
                    let snap = upd_state.set_status(
                        "update_available",
                        Some(ver.clone()),
                        Some(utc_timestamp_now()),
                        None,
                    );
                    if mode == CheckMode::StartupSilent || mode == CheckMode::MenuDialog {
                        pending_update = Some((ver, update));
                    }
                    snap
                }
                Ok(None) => {
                    let snap = upd_state.set_status(
                        "up_to_date",
                        None,
                        Some(utc_timestamp_now()),
                        None,
                    );
                    if mode == CheckMode::MenuDialog {
                        let dlg = app.clone();
                        let _ = tauri::async_runtime::spawn_blocking(move || {
                            dlg.dialog()
                                .message(format!("Hireframe {installed} is up to date."))
                                .title("No updates available")
                                .kind(MessageDialogKind::Info)
                                .blocking_show();
                        })
                        .await;
                    }
                    snap
                }
                Err(e) => {
                    let msg = e.to_string();
                    let snap = upd_state.set_status(
                        "error",
                        None,
                        Some(utc_timestamp_now()),
                        Some(msg.clone()),
                    );
                    if mode == CheckMode::MenuDialog {
                        let dlg = app.clone();
                        let _ = tauri::async_runtime::spawn_blocking(move || {
                            dlg.dialog()
                                .message(format!("Could not check for updates: {msg}"))
                                .title("Update check failed")
                                .kind(MessageDialogKind::Error)
                                .blocking_show();
                        })
                        .await;
                    }
                    snap
                }
            },
            Err(e) => {
                let msg = e.to_string();
                upd_state.set_status("error", None, Some(utc_timestamp_now()), Some(msg))
            }
        }
    };

    drop(check_guard);

    if let Some((ver, update)) = pending_update {
        if let Err(err) = confirm_and_install(&app, update).await {
            let snap = upd_state.set_status("error", Some(ver), None, Some(err.clone()));
            if mode == CheckMode::MenuDialog {
                let dlg = app.clone();
                let _ = tauri::async_runtime::spawn_blocking(move || {
                    dlg.dialog()
                        .message(format!("Could not install update: {err}"))
                        .title("Update installation failed")
                        .kind(MessageDialogKind::Error)
                        .blocking_show();
                })
                .await;
            }
            return snap;
        }
    }

    result
}

fn validate_external_http_url(raw: &str) -> Result<Url, String> {
    let parsed = Url::parse(raw.trim()).map_err(|_| "Invalid job URL.".to_string())?;
    let scheme = parsed.scheme();
    if scheme != "http" && scheme != "https" {
        return Err("Only http and https URLs can be opened externally.".to_string());
    }
    match parsed.host_str() {
        Some(h) if !h.is_empty() => Ok(parsed),
        _ => Err("External URL must include a host.".to_string()),
    }
}

#[tauri::command]
fn open_external_url(window: tauri::WebviewWindow, app: tauri::AppHandle, url: String) -> Result<(), String> {
    verify_command_origin(&window, &app)?;
    let parsed = validate_external_http_url(&url)?;
    app.opener()
        .open_url(parsed.as_str(), None::<&str>)
        .map_err(|e| format!("Could not open link: {e}"))
}

/// Shows one native, non-modal notification attributed to Hireframe. The text comes from the local
/// notifier (counts only). Length is capped so a page cannot use this as a general messaging channel.
#[tauri::command]
fn show_notification(window: tauri::WebviewWindow, app: tauri::AppHandle, title: String, body: String) -> Result<(), String> {
    verify_command_origin(&window, &app)?;
    let title: String = title.chars().take(80).collect();
    let body: String = body.chars().take(200).collect();
    let n = app.notification();
    if n.permission_state().map_err(|e| e.to_string())? != tauri_plugin_notification::PermissionState::Granted {
        let st = n.request_permission().map_err(|e| e.to_string())?;
        if st != tauri_plugin_notification::PermissionState::Granted {
            return Err("Notification permission was not granted.".to_string());
        }
    }
    n.builder()
        .title(title)
        .body(body)
        .show()
        .map_err(|e| format!("Could not show notification: {e}"))
}

#[tauri::command]
fn get_update_status(window: tauri::WebviewWindow, app: tauri::AppHandle) -> Result<UpdateStatusPayload, String> {
    verify_command_origin(&window, &app)?;
    Ok(app.state::<UpdaterState>().snapshot())
}

#[tauri::command]
async fn check_for_updates(window: tauri::WebviewWindow, app: tauri::AppHandle) -> Result<UpdateStatusPayload, String> {
    verify_command_origin(&window, &app)?;
    Ok(perform_update_check(app, CheckMode::SettingsCommand).await)
}

#[tauri::command]
async fn install_available_update(window: tauri::WebviewWindow, app: tauri::AppHandle) -> Result<UpdateStatusPayload, String> {
    verify_command_origin(&window, &app)?;
    if !has_updater_pubkey(&app) {
        return Err("Update signing public key is not configured.".to_string());
    }
    let upd_state = app.state::<UpdaterState>();
    if upd_state.installing.load(Ordering::SeqCst) {
        return Err("An update installation is already in progress.".to_string());
    }
    let check_guard = AtomicResetGuard::try_acquire(&upd_state.checking)
        .ok_or_else(|| "An update check is already in progress.".to_string())?;
    let updater = app.updater().map_err(|e| e.to_string())?;
    let found = updater.check().await.map_err(|e| {
        let msg = e.to_string();
        upd_state.set_status("error", None, Some(utc_timestamp_now()), Some(msg.clone()));
        msg
    })?;
    drop(check_guard);

    match found {
        Some(update) => {
            let ver = update.version.clone();
            if let Err(err) = confirm_and_install(&app, update).await {
                upd_state.set_status("error", Some(ver), None, Some(err.clone()));
                return Err(err);
            }
            Ok(upd_state.snapshot())
        }
        None => Ok(upd_state.set_status(
            "up_to_date",
            None,
            Some(utc_timestamp_now()),
            None,
        )),
    }
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .plugin(tauri_plugin_opener::init())
        .plugin(tauri_plugin_updater::Builder::new().build())
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_notification::init())
        .manage(BackendState(Mutex::new(None)))
        .manage(BackendPort(AtomicU16::new(0)))
        .manage(UpdaterState::new(env!("CARGO_PKG_VERSION").to_string()))
        .invoke_handler(tauri::generate_handler![
            get_update_status,
            check_for_updates,
            install_available_update,
            open_external_url,
            show_notification
        ])
        .setup(|app| {
            let menu = Menu::default(app.handle())?;
            let check_item = MenuItem::with_id(
                app,
                "check-for-updates",
                "Check for Updates…",
                true,
                None::<&str>,
            )?;
            #[cfg(target_os = "macos")]
            {
                if let Some(tauri::menu::MenuItemKind::Submenu(app_menu)) = menu.items()?.first() {
                    let _ = app_menu.insert(&check_item, 1);
                }
            }
            #[cfg(not(target_os = "macos"))]
            {
                let help_menu = SubmenuBuilder::new(app, "Help")
                    .item(&check_item)
                    .build()?;
                let _ = menu.append(&help_menu);
            }
            app.set_menu(menu)?;

            let handle = app.handle().clone();
            let nav_handle = handle.clone();
            let new_win_handle = handle.clone();
            let window = WebviewWindowBuilder::new(app, "main", WebviewUrl::App("index.html".into()))
                .title("Hireframe")
                .inner_size(1280.0, 840.0)
                .min_inner_size(900.0, 600.0)
                .resizable(true)
                .on_navigation(move |url| {
                    let allowed_port = nav_handle.state::<BackendPort>().0.load(Ordering::SeqCst);
                    if is_internal_url(&url, allowed_port) {
                        true
                    } else {
                        if let Ok(parsed) = validate_external_http_url(url.as_str()) {
                            if let Err(e) = nav_handle.opener().open_url(parsed.as_str(), None::<&str>) {
                                eprintln!("open_url error (on_navigation): {e}");
                            }
                        }
                        false
                    }
                })
                .on_new_window(move |url, _features| {
                    if let Ok(parsed) = validate_external_http_url(url.as_str()) {
                        if let Err(e) = new_win_handle.opener().open_url(parsed.as_str(), None::<&str>) {
                            eprintln!("open_url error (on_new_window): {e}");
                        }
                    }
                    NewWindowResponse::Deny
                })
                .build()?;

            // Optional background update check (only when a signing pubkey is configured)
            if has_updater_pubkey(&handle) {
                let upd_handle = handle.clone();
                tauri::async_runtime::spawn(async move {
                    let _ = perform_update_check(upd_handle, CheckMode::StartupSilent).await;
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
                    let mut reader = BufReader::new(err);
                    let mut buf = Vec::new();
                    loop {
                        buf.clear();
                        match reader.read_until(b'\n', &mut buf) {
                            Ok(0) | Err(_) => break,
                            Ok(_) => {
                                let line = String::from_utf8_lossy(&buf);
                                if let Ok(mut out) = stderr_buf_clone.lock() {
                                    if out.len() < 4000 {
                                        out.push_str(&line);
                                    }
                                }
                            }
                        }
                    }
                });
            }

            let win_clone = window.clone();
            let port_handle = handle.clone();
            std::thread::spawn(move || {
                let navigated = if let Some(out) = stdout {
                    let reader = BufReader::new(out);
                    drain_stdout(reader, |payload| {
                        port_handle.state::<BackendPort>().0.store(payload.port, Ordering::SeqCst);
                        if let Ok(parsed) = Url::parse(&payload.url) {
                            let _ = win_clone.navigate(parsed);
                        }
                    })
                } else {
                    false
                };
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
        .on_menu_event(|app, event| {
            if event.id() == "check-for-updates" {
                let upd_handle = app.clone();
                tauri::async_runtime::spawn(async move {
                    let _ = perform_update_check(upd_handle, CheckMode::MenuDialog).await;
                });
            }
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

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn updater_state_tracks_transitions_and_concurrent_guard() {
        let st = UpdaterState::new("0.6.0".to_string());
        let init = st.snapshot();
        assert_eq!(init.installed_version, "0.6.0");
        assert_eq!(init.state, "idle");
        assert!(init.last_checked.is_none());

        {
            let _g1 = AtomicResetGuard::try_acquire(&st.checking).expect("first acquire");
            assert!(AtomicResetGuard::try_acquire(&st.checking).is_none());
        }
        // Guard dropped -> re-acquire succeeds
        assert!(AtomicResetGuard::try_acquire(&st.checking).is_some());

        let avail = st.set_status(
            "update_available",
            Some("0.7.0".to_string()),
            Some("unix:1700000000".to_string()),
            None,
        );
        assert_eq!(avail.state, "update_available");
        assert_eq!(avail.available_version.as_deref(), Some("0.7.0"));

        let err_snap = st.set_status(
            "error",
            Some("0.7.0".to_string()),
            None,
            Some("signature mismatch".to_string()),
        );
        assert_eq!(err_snap.state, "error");
        assert_eq!(err_snap.error.as_deref(), Some("signature mismatch"));
        assert_eq!(err_snap.last_checked.as_deref(), Some("unix:1700000000"));
    }

    #[test]
    fn internal_url_restricts_to_exact_backend_port_protocol_and_path() {
        let own = Url::parse("http://127.0.0.1:41234/app/#settings").unwrap();
        let own_root = Url::parse("http://127.0.0.1:41234/app").unwrap();
        let https_own = Url::parse("https://127.0.0.1:41234/app/").unwrap();
        let other_port = Url::parse("http://127.0.0.1:9999/app/").unwrap();
        let other_path = Url::parse("http://127.0.0.1:41234/other").unwrap();
        let localhost_other = Url::parse("http://localhost:41234/app/").unwrap();
        let ipv6_loopback = Url::parse("http://[::1]:41234/app/").unwrap();
        let external = Url::parse("https://example.com").unwrap();

        assert!(is_authorized_app_url(&own, 41234));
        assert!(is_authorized_app_url(&own_root, 41234));
        assert!(is_internal_url(&own, 41234));

        assert!(!is_authorized_app_url(&https_own, 41234));
        assert!(!is_internal_url(&https_own, 41234));
        assert!(!is_authorized_app_url(&other_port, 41234));
        assert!(!is_authorized_app_url(&other_path, 41234));
        assert!(!is_authorized_app_url(&own, 0));
        assert!(!is_authorized_app_url(&localhost_other, 41234));
        assert!(!is_authorized_app_url(&ipv6_loopback, 41234));
        assert!(!is_internal_url(&external, 41234));
    }

    #[test]
    fn install_guard_blocks_concurrent_install_fast() {
        let st = UpdaterState::new("0.6.0".to_string());
        let _ig = AtomicResetGuard::try_acquire(&st.installing).expect("first install");
        assert!(st.installing.load(Ordering::SeqCst));
        assert!(AtomicResetGuard::try_acquire(&st.installing).is_none());
    }

    #[test]
    fn drain_stdout_survives_invalid_utf8_and_drains_to_eof() {
        let mut raw = Vec::new();
        raw.extend_from_slice(b"pre-\xff-invalid\n");
        raw.extend_from_slice(b"HIREFRAME_READY {\"url\":\"http://127.0.0.1:41234/app/\",\"port\":41234,\"data\":\"/tmp/d\"}\n");
        raw.extend_from_slice(b"post-\xfe-\x80-invalid\nfinal-line");
        let mut cursor = std::io::Cursor::new(raw);
        let mut seen_port = 0u16;
        let navigated = drain_stdout(&mut cursor, |p| {
            seen_port = p.port;
        });
        assert!(navigated);
        assert_eq!(seen_port, 41234);
        assert_eq!(cursor.position() as usize, cursor.get_ref().len());
    }

    #[test]
    fn external_url_validator_allows_only_http_and_https() {
        assert!(validate_external_http_url("https://example.com/jobs/1").is_ok());
        assert!(validate_external_http_url("http://example.com/jobs/1").is_ok());
        assert!(validate_external_http_url("file:///etc/passwd").is_err());
        assert!(validate_external_http_url("javascript:alert(1)").is_err());
        assert!(validate_external_http_url("mailto:test@example.com").is_err());
        assert!(validate_external_http_url("not-a-url").is_err());
        assert!(validate_external_http_url("https://").is_err());
    }

    #[test]
    fn capability_allows_app_commands_on_loopback_origin_without_path() {
        let raw = include_str!("../capabilities/default.json");
        let cap: serde_json::Value = serde_json::from_str(raw).expect("valid default.json");
        let urls = cap["remote"]["urls"].as_array().expect("remote.urls array");
        assert_eq!(urls.len(), 1);
        assert_eq!(urls[0].as_str(), Some("http://127.0.0.1:*"));
        let perms: Vec<&str> = cap["permissions"]
            .as_array()
            .expect("permissions array")
            .iter()
            .filter_map(|v| v.as_str())
            .collect();
        for req in [
            "allow-get-update-status",
            "allow-check-for-updates",
            "allow-install-available-update",
            "allow-open-external-url",
            "allow-show-notification",
        ] {
            assert!(perms.contains(&req), "missing permission {req}");
        }
    }
}
