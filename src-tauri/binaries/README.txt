Drop the three PyInstaller-built worker binaries here, named per Tauri's
platform-suffix convention, e.g.:

  bridge-engine-x86_64-pc-windows-msvc.exe
  bridge-usfm-checker-x86_64-pc-windows-msvc.exe
  bridge-print-preview-x86_64-pc-windows-msvc.exe
  bridge-engine-x86_64-apple-darwin
  bridge-usfm-checker-x86_64-apple-darwin
  bridge-engine-aarch64-apple-darwin
  bridge-usfm-checker-aarch64-apple-darwin
  bridge-engine-x86_64-unknown-linux-gnu
  bridge-usfm-checker-x86_64-unknown-linux-gnu

Build it from /engine with:

  cd engine
  pip install -e ".[dev]"
  pyinstaller --clean --noconfirm bridge-engine.spec
  pyinstaller --clean --noconfirm bridge-usfm-checker.spec
  pyinstaller --clean --noconfirm bridge-print-preview.spec

Then copy dist/bridge-engine, dist/bridge-usfm-checker and
dist/bridge-print-preview (or their .exe forms) into this folder with the correct target-triple suffix.
tauri.conf.json's bundle.externalBin entries pick them up automatically.

The other platforms follow the same pattern for all three names.

From the repository root, scripts/build-sidecars.ps1 performs the three builds,
discovers the local Rust target triple, and copies the artifacts here.

bridge-print-preview (#532) is the print preview's Typst compiler. Bridge
runs without it; only Print preview says it is not available.
