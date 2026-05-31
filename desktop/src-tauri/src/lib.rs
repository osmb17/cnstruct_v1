use std::sync::Mutex;

use tauri::Manager;
use tauri_plugin_shell::process::{CommandChild, CommandEvent};
use tauri_plugin_shell::ShellExt;

/// Fixed port the bundled sidecar listens on in production. The frontend build
/// targets this via VITE_API_BASE (see desktop/.env.production). Kept distinct
/// from the dev port (8000) so a dev sidecar and an installed app don't clash.
const SIDECAR_PORT: &str = "8765";

/// Holds the spawned sidecar so we can terminate it when the app exits.
struct SidecarProcess(Mutex<Option<CommandChild>>);

fn spawn_sidecar(app: &tauri::AppHandle) {
    let sidecar = match app.shell().sidecar("cnstruct-server") {
        // Pass our own PID so the sidecar can self-terminate if this app dies
        // (its watchdog polls CNSTRUCT_PARENT_PID), preventing an orphaned
        // process from holding the port.
        Ok(cmd) => cmd
            .args([SIDECAR_PORT])
            .env("CNSTRUCT_PARENT_PID", std::process::id().to_string()),
        Err(e) => {
            log::error!("could not locate sidecar binary: {e}");
            return;
        }
    };

    match sidecar.spawn() {
        Ok((mut rx, child)) => {
            app.manage(SidecarProcess(Mutex::new(Some(child))));
            // Drain the sidecar's output so its pipe never fills and blocks.
            tauri::async_runtime::spawn(async move {
                while let Some(event) = rx.recv().await {
                    match event {
                        CommandEvent::Stderr(bytes) | CommandEvent::Stdout(bytes) => {
                            log::info!("[sidecar] {}", String::from_utf8_lossy(&bytes));
                        }
                        CommandEvent::Terminated(payload) => {
                            log::warn!("[sidecar] terminated: {:?}", payload);
                            break;
                        }
                        _ => {}
                    }
                }
            });
        }
        Err(e) => log::error!("failed to spawn sidecar: {e}"),
    }
}

fn kill_sidecar(app: &tauri::AppHandle) {
    if let Some(state) = app.try_state::<SidecarProcess>() {
        if let Ok(mut guard) = state.0.lock() {
            if let Some(child) = guard.take() {
                let _ = child.kill();
            }
        }
    }
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .plugin(tauri_plugin_shell::init())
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
