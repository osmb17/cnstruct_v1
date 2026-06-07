use std::process::{Child, Command};
use std::sync::Mutex;

use tauri::Manager;

/// Fixed port the bundled sidecar listens on in production. The frontend build
/// targets this via VITE_API_BASE (see desktop/.env.production). Kept distinct
/// from the dev port (8000) so a dev sidecar and an installed app don't clash.
const SIDECAR_PORT: &str = "8765";

/// Holds the spawned sidecar so we can terminate it when the app exits.
struct SidecarProcess(Mutex<Option<Child>>);

fn spawn_sidecar(app: &tauri::AppHandle) {
    // The sidecar ships as a PyInstaller one-dir under Resources/cnstruct-server/
    // (bundled via tauri.conf bundle.resources). One-dir avoids the slow
    // per-launch extraction of a one-file binary.
    let resource_dir = match app.path().resource_dir() {
        Ok(d) => d,
        Err(e) => {
            log::error!("could not resolve resource dir: {e}");
            return;
        }
    };
    // Glob-bundled resources preserve their path relative to src-tauri, so the
    // one-dir lands under Resources/sidecar/cnstruct-server/.
    let exe = resource_dir
        .join("sidecar")
        .join("cnstruct-server")
        .join("cnstruct-server");

    // Pass our own PID so the sidecar can self-terminate if this app dies (its
    // watchdog polls CNSTRUCT_PARENT_PID), preventing an orphaned process from
    // holding the port.
    match Command::new(&exe)
        .arg(SIDECAR_PORT)
        .env("CNSTRUCT_PARENT_PID", std::process::id().to_string())
        .spawn()
    {
        Ok(child) => {
            app.manage(SidecarProcess(Mutex::new(Some(child))));
        }
        Err(e) => log::error!("failed to spawn sidecar at {exe:?}: {e}"),
    }
}

fn kill_sidecar(app: &tauri::AppHandle) {
    if let Some(state) = app.try_state::<SidecarProcess>() {
        if let Ok(mut guard) = state.0.lock() {
            if let Some(mut child) = guard.take() {
                let _ = child.kill();
            }
        }
    }
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .setup(|app| {
            if cfg!(debug_assertions) {
                app.handle().plugin(
                    tauri_plugin_log::Builder::default()
                        .level(log::LevelFilter::Info)
                        .build(),
                )?;
            }

            // In dev the sidecar is run separately (run-dev.sh) on port 8000 and
            // reached through the Vite proxy, so only spawn the bundled sidecar
            // in a release build.
            if !cfg!(debug_assertions) {
                spawn_sidecar(app.handle());
            }
            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("error while building tauri application")
        .run(|app_handle, event| {
            if let tauri::RunEvent::ExitRequested { .. } = event {
                kill_sidecar(app_handle);
            }
        });
}
