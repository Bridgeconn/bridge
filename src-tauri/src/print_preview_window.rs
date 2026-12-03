//! #533: the print preview in a window of its own, so it can be made large
//! or moved to a second monitor. One more view over the existing engine, never
//! another session. Opened from the Print preview dialog in the main window.
use tauri::{AppHandle, Manager, WebviewWindow};
use tauri_plugin_window_state::{AppHandleExt, StateFlags};

pub const LABEL: &str = "print-preview";

#[tauri::command]
pub async fn print_preview_window(app: AppHandle, window: WebviewWindow, action: String) -> Result<(), String> {
    if window.label() != "main" && window.label() != LABEL {
        return Err("Unsupported print preview window caller".into());
    }
    match action.as_str() {
        "open" => {
            // Created hidden at startup, like the alignment window: opening
            // only reveals it (see alignment_window.rs for why).
            let view = app.get_webview_window(LABEL)
                .ok_or("The print preview window is unavailable. Restart Bridge.")?;
            // On the main thread: see window_state.rs for why a command
            // must not restore or save window state itself.
            crate::window_state::reveal(&app, view).await
        }
        "hide" => {
            if let Some(view) = app.get_webview_window(LABEL) {
                crate::window_state::save_and_hide(&app, view).await?;
            }
            Ok(())
        }
        _ => Err("Unsupported print preview window action".into()),
    }
}

pub fn close_with_main(app: &AppHandle) {
    if let Some(view) = app.get_webview_window(LABEL) {
        let _ = app.save_window_state(StateFlags::all());
        let _ = view.destroy();
    }
}
