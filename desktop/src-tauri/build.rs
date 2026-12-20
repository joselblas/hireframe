fn main() {
    tauri_build::try_build(
        tauri_build::Attributes::new().app_manifest(
            tauri_build::AppManifest::new().commands(&[
                "get_update_status",
                "check_for_updates",
                "install_available_update",
                "open_external_url",
                "show_notification",
            ]),
        ),
    )
    .expect("failed to run tauri-build");
}
