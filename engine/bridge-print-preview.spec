# -*- mode: python ; coding: utf-8 -*-

# #532: the print preview's helper. One program, `print_preview_main.py`, and
# the Typst compiler it alone imports (the `typst` package, pinned in
# pyproject.toml and the constraints file).
#
# It is its own executable, beside bridge-engine as bridge-usfm-checker is,
# and not a mode of bridge-engine, for a measured reason: a onefile executable
# unpacks all of itself at every launch, and the compiler's module is 62 MB.
# Built into bridge-engine it took the engine from 20.9 MB to 49.7 MB, added
# about one second to every engine start (ping 1.9 s -> 2.8-3.0 s) and 0.6 to
# 0.8 s to every `--proofread-tool` call (2026-12-03, docs/BUILD_LOG.md). Here
# only a preview pays for it: this helper starts in about 1.6 s.
#
# No data files: the page styles and fonts are the engine's (print_templates/
# in bridge-engine.spec, resources/fonts/print through bundle.resources). The
# engine copies the styles into a run folder and names the font folders in the
# job file this helper is handed.

a = Analysis(
    ['print_preview_main.py'],
    pathex=[],
    binaries=[],
    datas=[],
    # `typst` is imported inside the two job functions, so that `--version`
    # and a malformed call answer without loading 62 MB; named here so the
    # freeze does not depend on analysis finding a function-level import.
    hiddenimports=['typst'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='bridge-print-preview',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    # See bridge-engine.spec's comment on UPX.
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
