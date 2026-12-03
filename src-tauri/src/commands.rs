//! Tauri commands exposed to the frontend via `invoke()`.
//!
//! Every BridgeEngine protocol method (engine/bridge_service.py) goes through
//! one generic command, `engine_call`, which forwards the method name and its
//! params to EngineSidecar::send_request unchanged. The frontend's api client
//! (src/lib/api/bridgeClient.ts) owns the typed surface: it names the method,
//! builds the params object the engine expects, and unwraps the envelope. The
//! per-method timeout table in sidecar.rs keys on the same method string, so
//! adding a protocol method is an engine handler plus one client line and no
//! Rust rebuild (#115; before it, 90 one-line forwarders lived here).
//!
//! The commands that stay named are the ones that are not engine calls: the
//! sidecar's own diagnostics log and the native OS file dialogs.

use crate::sidecar::EngineSidecar;
use serde_json::Value;
use tauri::State;
use tauri_plugin_dialog::DialogExt;
use tauri_plugin_shell::ShellExt;

/// Forward one protocol request to bridge-engine. `method` is the engine's
/// method string (e.g. "project.open"); `params` is passed through verbatim,
/// and the engine's own dispatcher applies its defaults for absent keys (the
/// same defaults the removed Rust forwarders used to fill in). The result is
/// the raw engine envelope; bridgeClient.ts unwraps `success` / `result`.
#[tauri::command]
pub async fn engine_call(
    app: tauri::AppHandle,
    sidecar: State<'_, EngineSidecar>,
    method: String,
    params: Option<Value>,
) -> Result<Value, String> {
    // A request may arrive before the setup hook has started the engine;
    // see EngineSidecar::remember_app.
    sidecar.remember_app(&app).await;
    sidecar
        .send_request(&method, params.unwrap_or_else(|| serde_json::json!({})))
        .await
}

#[tauri::command]
pub async fn engine_log_recent(
    sidecar: State<'_, EngineSidecar>,
    limit: Option<usize>,
) -> Result<Vec<crate::sidecar::LogEntry>, String> {
    Ok(sidecar.recent_log(limit.unwrap_or(200)).await)
}

/// The loading screen's one catch-up call (#233): stages that already
/// happened, whether the engine is up or failed, the version and the paths
/// "Copy diagnostics" prints. Live updates after it arrive as `engine-stage`.
/// The frontend's own diagnostics line (#232): the responsiveness samples
/// land in the same log the sidecar's events do, so one file carries both.
#[tauri::command]
pub async fn frontend_log(
    sidecar: State<'_, EngineSidecar>,
    level: String,
    message: String,
) -> Result<(), String> {
    sidecar.log_from_frontend(&level, message).await;
    Ok(())
}

#[tauri::command]
pub async fn engine_startup_state(
    app: tauri::AppHandle,
    sidecar: State<'_, EngineSidecar>,
) -> Result<crate::sidecar::StartupState, String> {
    Ok(sidecar.startup_state(&app).await)
}

/// #287: the main window starts hidden behind the splash window. The frontend
/// calls this once startup has succeeded or failed; see `crate::reveal_main`.
#[tauri::command]
pub fn reveal_main_window(app: tauri::AppHandle) {
    crate::reveal_main(&app);
}

#[tauri::command]
pub async fn pick_project_folder(app: tauri::AppHandle) -> Result<Option<String>, String> {
    let (tx, rx) = tokio::sync::oneshot::channel();
    app.dialog().file().pick_folder(move |folder| {
        let _ = tx.send(folder.map(|f| f.to_string()));
    });
    rx.await
        .map_err(|e| format!("folder picker cancelled unexpectedly: {e}"))
}

#[tauri::command]
pub async fn pick_import_file(app: tauri::AppHandle) -> Result<Option<String>, String> {
    let (tx, rx) = tokio::sync::oneshot::channel();
    app.dialog()
        .file()
        .add_filter(
            "Bible translation projects",
            &["usfm", "sfm", "txt", "tcore", "tstudio", "zip"],
        )
        .pick_file(move |file| {
            let _ = tx.send(file.map(|f| f.to_string()));
        });
    rx.await
        .map_err(|e| format!("file picker cancelled unexpectedly: {e}"))
}

/// Several Scripture files at once, for adding books to an existing project
/// (Project Home > Add books). Same filter as `pick_import_file`; an empty
/// vector means the dialog was cancelled.
#[tauri::command]
pub async fn pick_import_files(app: tauri::AppHandle) -> Result<Vec<String>, String> {
    let (tx, rx) = tokio::sync::oneshot::channel();
    app.dialog()
        .file()
        .add_filter(
            "Bible translation projects",
            &["usfm", "sfm", "txt", "tcore", "tstudio", "zip"],
        )
        .pick_files(move |files| {
            let paths = files
                .unwrap_or_default()
                .into_iter()
                .map(|f| f.to_string())
                .collect::<Vec<_>>();
            let _ = tx.send(paths);
        });
    rx.await
        .map_err(|e| format!("file picker cancelled unexpectedly: {e}"))
}

/// A JSON file to read, e.g. a house-style export from another book
/// (layered-rules Phase 6.4, housestyle.import).
#[tauri::command]
pub async fn pick_json_file(app: tauri::AppHandle) -> Result<Option<String>, String> {
    let (tx, rx) = tokio::sync::oneshot::channel();
    app.dialog()
        .file()
        .add_filter("JSON", &["json"])
        .pick_file(move |file| {
            let _ = tx.send(file.map(|f| f.to_string()));
        });
    rx.await
        .map_err(|e| format!("file picker cancelled unexpectedly: {e}"))
}

/// A font file to add for print preview (#532). Typst reads TrueType and
/// OpenType files and collections of them; it does not read WOFF or WOFF2, so
/// those are not offered. The engine copies the chosen file; this only names it.
#[tauri::command]
pub async fn pick_font_file(app: tauri::AppHandle) -> Result<Option<String>, String> {
    let (tx, rx) = tokio::sync::oneshot::channel();
    app.dialog()
        .file()
        .add_filter("Fonts", &["ttf", "otf", "ttc", "otc"])
        .pick_file(move |file| {
            let _ = tx.send(file.map(|f| f.to_string()));
        });
    rx.await
        .map_err(|e| format!("file picker cancelled unexpectedly: {e}"))
}

#[tauri::command]
pub async fn pick_save_path(
    app: tauri::AppHandle,
    default_name: String,
) -> Result<Option<String>, String> {
    let (tx, rx) = tokio::sync::oneshot::channel();
    app.dialog()
        .file()
        .set_file_name(&default_name)
        .save_file(move |path| {
            let _ = tx.send(path.map(|p| p.to_string()));
        });
    rx.await
        .map_err(|e| format!("save dialog cancelled unexpectedly: {e}"))
}

/// The kinds of file `open_path` hands to the OS: a report or an export
/// Bridge (or, #505, the proofreading toolkit it runs) wrote. Documents only:
/// nothing here is a program, a script or a shortcut.
fn is_report_or_export(path: &std::path::Path) -> bool {
    let extension = path
        .extension()
        .and_then(|e| e.to_str())
        .map(|e| e.to_ascii_lowercase())
        .unwrap_or_default();
    // #505: `xlsx` is the proofreading run's workbook (one per book, and
    // QA_Run_Report.xlsx for the run).
    matches!(extension.as_str(), "html" | "htm" | "csv" | "txt" | "xlsx")
}

/// #434: open a file Bridge wrote -- a saved Paratext review report -- in
/// whatever the OS opens it with (the default browser for .html). Only a
/// regular file that exists is handed over, so the command cannot be used to
/// launch an arbitrary program or URL from the page.
// tauri-plugin-shell's `open` is deprecated in favour of tauri-plugin-opener;
// it still works, and adding a plugin for one call is not worth a second
// permission surface. Revisit when the shell plugin drops it.
#[allow(deprecated)]
#[tauri::command]
pub async fn open_path(app: tauri::AppHandle, path: String) -> Result<(), String> {
    let target = std::path::PathBuf::from(&path);
    if !target.is_file() {
        return Err(format!("{path} is not a file"));
    }
    if !is_report_or_export(&target) {
        return Err(format!("{path} is not a report or export file"));
    }
    app.shell()
        .open(target.to_string_lossy().to_string(), None)
        .map_err(|e| format!("could not open {path}: {e}"))
}

#[cfg(test)]
mod tests {
    use super::is_report_or_export;
    use std::path::Path;

    #[test]
    fn open_path_takes_reports_and_exports_only() {
        for name in [
            "report.html", "REPORT.HTM", "issues.csv", "notes.txt",
            // #505: the proofreading run's workbooks.
            "QA_Run_Report.xlsx", "GEN_QA_Report.XLSX",
        ] {
            assert!(is_report_or_export(Path::new(name)), "{name} should open");
        }
        for name in [
            "tool.exe", "run.bat", "script.ps1", "link.lnk", "macro.xlsm", "notes.xml",
            "no_extension", "archive.csv.exe", "",
        ] {
            assert!(!is_report_or_export(Path::new(name)), "{name} must not open");
        }
    }
}
