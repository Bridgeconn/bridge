"""Compiles one print preview with Typst, or lists fonts (#532).

`bridge-engine --print-preview <job.json>` from the frozen exe, or
`python print_preview_main.py <job.json>` from source. Each call is its own
short-lived process, for the reasons `proofread_tool_main.py` gives and two
more: a typesetter fault (a Rust panic inside the `typst` extension) must not
take down the one long-lived engine of the session, and a compile the reviewer
no longer wants is stopped by ending this process.

This is the only module that imports `typst`. The engine never does: it writes
the Typst source (`tc_ai_bridge/print_typst.py`), writes a job file, starts
this, and reads the result file.

The job file is JSON:

    {"mode": "compile", "main": ".../main.typ", "root": ".../<run folder>",
     "fontPaths": [...], "ignoreSystemFonts": false, "sysInputs": {...},
     "packagePath": "...", "packageCachePath": "...",
     "pagesDir": ".../pages", "pdf": ".../preview.pdf", "result": ".../result.json"}

    {"mode": "fonts", "fontPaths": [...], "includeSystemFonts": true,
     "result": ".../fonts.json"}

The answer goes to the `result` file and, as one line, to stdout. It is
`{"ok": true, ...}` or `{"ok": false, "error": ..., "diagnostic": ..., "hints": [...]}`.
Nothing here reads a project: the job names files in a derived run folder.
"""
from __future__ import annotations

import json
import re
import sys
import time
import traceback
from collections import Counter
from pathlib import Path
from typing import Any

# How many distinct warnings a result carries. A book repeats the same few.
MAX_WARNINGS = 40

_SVG_VIEWBOX = re.compile(rb'viewBox="0 0 ([0-9.]+) ([0-9.]+)"')


def _utf8_streams() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]
        except (AttributeError, ValueError):
            pass


def _warnings(found: list[Any]) -> list[dict[str, Any]]:
    """Each distinct warning once, with how often it was raised."""
    counts: Counter[str] = Counter()
    hints: dict[str, list[str]] = {}
    for warning in found:
        message = str(getattr(warning, "message", warning))
        counts[message] += 1
        hints.setdefault(message, [str(hint) for hint in (getattr(warning, "hints", None) or [])])
    return [
        {"message": message, "count": count, "hints": hints[message]}
        for message, count in counts.most_common(MAX_WARNINGS)
    ]


def page_size(svg: bytes) -> tuple[float, float] | None:
    """A page's width and height in points, from its SVG view box."""
    match = _SVG_VIEWBOX.search(svg[:2000])
    return (float(match.group(1)), float(match.group(2))) if match else None


def compile_job(job: dict[str, Any]) -> dict[str, Any]:
    import typst

    started = time.perf_counter()
    pages_dir = Path(job["pagesDir"])
    pages_dir.mkdir(parents=True, exist_ok=True)
    for stale in pages_dir.glob("page-*.svg"):
        stale.unlink()
    compiler = typst.Compiler(
        input=str(job["main"]),
        root=str(job["root"]),
        font_paths=[str(path) for path in job.get("fontPaths") or []],
        ignore_system_fonts=bool(job.get("ignoreSystemFonts")),
        sys_inputs={str(key): str(value) for key, value in (job.get("sysInputs") or {}).items()},
        package_path=job.get("packagePath") or None,
        package_cache_path=job.get("packageCachePath") or None,
    )
    pages, found = compiler.compile_with_warnings(format="svg")
    if isinstance(pages, bytes):
        pages = [pages]
    pages = list(pages or [])
    for number, page in enumerate(pages, start=1):
        (pages_dir / f"page-{number:04d}.svg").write_bytes(page)
    size = page_size(pages[0]) if pages else None
    laid_out = time.perf_counter() - started
    pdf_path = job.get("pdf")
    if pdf_path:
        # The same compiler, so the layout is not done twice: the PDF is the
        # pages just written, and a later save only copies this file.
        compiler.compile(format="pdf", output=str(pdf_path))
    return {
        "ok": True,
        "pages": len(pages),
        "pageWidth": size[0] if size else None,
        "pageHeight": size[1] if size else None,
        "pdf": str(pdf_path) if pdf_path else None,
        "warnings": _warnings(list(found or [])),
        "layoutSeconds": round(laid_out, 3),
        "seconds": round(time.perf_counter() - started, 3),
    }


def fonts_job(job: dict[str, Any]) -> dict[str, Any]:
    import typst

    book = typst.Fonts(
        include_system_fonts=bool(job.get("includeSystemFonts", True)),
        include_embedded_fonts=bool(job.get("includeEmbeddedFonts", True)),
        font_paths=[str(path) for path in job.get("fontPaths") or []],
    )
    return {
        "ok": True,
        "fonts": [
            {"family": info.family, "style": info.style, "weight": info.weight,
             "path": info.path, "index": info.index}
            for info in book.fonts()
        ],
    }


def run(job: dict[str, Any]) -> dict[str, Any]:
    mode = str(job.get("mode") or "")
    if mode == "compile":
        return compile_job(job)
    if mode == "fonts":
        return fonts_job(job)
    return {"ok": False, "error": f"Unknown print preview job mode: {mode or '(none)'}"}


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    _utf8_streams()
    if args == ["--version"]:
        import typst

        print(f"bridge-print-preview typst-py {getattr(typst, '__version__', 'unknown')}")
        return 0
    if len(args) != 1:
        print("Usage: --print-preview <job.json>", file=sys.stderr)
        return 2
    result_path: Path | None = None
    try:
        job = json.loads(Path(args[0]).read_text(encoding="utf-8"))
        if job.get("result"):
            result_path = Path(str(job["result"]))
        result = run(job)
    except Exception as exc:  # noqa: BLE001 - a worker must answer, not die silently
        if type(exc).__name__ == "TypstError":
            result = {
                "ok": False,
                "error": str(getattr(exc, "message", exc)),
                "diagnostic": str(getattr(exc, "diagnostic", "")),
                "hints": [str(hint) for hint in (getattr(exc, "hints", None) or [])],
            }
        else:
            traceback.print_exc(file=sys.stderr)
            result = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
    line = json.dumps(result, ensure_ascii=False)
    if result_path is not None:
        result_path.parent.mkdir(parents=True, exist_ok=True)
        result_path.write_text(line, encoding="utf-8")
    print(line)
    sys.stdout.flush()
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
