"""The print preview as the engine offers it: `printPreview.*` (#532).

`BridgeEngine` owns one `PrintPreviewService` and hands every `printPreview.*`
request to it, as it does for proofreading and for the same reason: a feature
with its own job, its own helper and its own files stays out of
`bridge_service.py`.

Four modules sit under this one. `tc_ai_bridge/print_typst.py` turns a book's
stored text into a Typst document; `print_preview_jobs.py` runs one compile at
a time off the dispatcher's thread; `print_preview_main.py` is the helper that
compiles, the only importer of `typst`; `print_templates/` holds the page
styles. This module is what knows the engine: which book is open, where the
run folder is, which fonts there are.

What a preview touches:

- it **reads** the open book as the reader does: stored verse text, headings,
  header lines, and the paragraph openers only the preserved source knows;
- it **writes** its run folder under `<data>/print-preview/<project>/<BOOK>/`
  (the Typst document, the pages, one PDF), the file a reviewer saves a PDF
  to, and, when a reviewer adds a font, `<data>/fonts/`;
- it **never** writes to the project folder, to a database or to Paratext, and
  nothing it makes is read back as Scripture.

It needs no network. The Typst document imports only the bundled style files;
the helper is given a package cache inside the run folder, so a compile that
ever did reach for a download would leave it there and not in the user's
profile.

The helper is a separate executable, `bridge-print-preview`, beside the
engine, as `bridge-usfm-checker` is. Built into `bridge-engine` the same
compiler added about one second to every engine start and 0.6 to 0.8 s to
every proofreading tool call (measured 2026-12-03, docs/BUILD_LOG.md): a
onefile executable unpacks all of itself at each launch, and the compiler is
62 MB that only a preview uses.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from importlib.util import find_spec
from pathlib import Path
from typing import Any, Optional

import print_preview_jobs as jobs
from tc_ai_bridge.indic_syllables import SOFT_HYPHEN, ZERO_WIDTH_SPACE
from tc_ai_bridge.lexicon_resources import bundled_resources_root
from tc_ai_bridge.print_typst import BookSource, ChapterSource, emit_book
from tc_ai_bridge.proofreading import run_folder_name
from tc_ai_bridge.tc_project import ProjectError

HELPER_BINARY_NAME = "bridge-print-preview"
HELPER_OVERRIDE_ENV = "BRIDGE_PRINT_PREVIEW_HELPER"
HELPER_SCRIPT = Path(__file__).resolve().parent / "print_preview_main.py"

# A whole Gospel sets in a few seconds; the Psalms or a slow disk may take
# longer. Past this the helper is ended and the preview fails.
COMPILE_TIMEOUT_SECONDS = 300.0
# Listing every installed font took about three seconds on a Windows machine
# with 184 families, plus the helper's start.
FONT_SCAN_TIMEOUT_SECONDS = 120.0

FONT_EXTENSIONS = frozenset({".ttf", ".otf", ".ttc", ".otc"})
# Typst reads none of these; saying so beats a font that silently never shows.
WEB_FONT_EXTENSIONS = frozenset({".woff", ".woff2", ".eot"})
MAX_FONT_BYTES = 80 * 1024 * 1024

PAPERS = {"a4": "a4", "letter": "us-letter"}
# What is drawn where a word is broken by Bridge's own rule: a hyphen, or nothing.
HYPHEN_MARKS = {"hyphen": SOFT_HYPHEN, "none": ZERO_WIDTH_SPACE}
# The size of the body text, in points. The page styles were written at 9;
# everything else on the page (headings, notes, verse numbers) is set relative
# to it and scales with it.
DEFAULT_FONT_SIZE = 9.0
MIN_FONT_SIZE, MAX_FONT_SIZE, FONT_SIZE_STEP = 6.0, 16.0, 0.5
OPTION_DEFAULTS: dict[str, Any] = {
    "columns": 1, "paper": "a4", "font": "", "fontSize": DEFAULT_FONT_SIZE, "hyphenation": True, "hyphenMark": "hyphen",
    "letterSpacing": False, "footnotes": True,
    "crossrefs": True, "pageNumbers": True, "verseNumbers": True, "dropCaps": True,
}
_SWITCHES = ("hyphenation", "letterSpacing", "footnotes", "crossrefs", "pageNumbers", "verseNumbers", "dropCaps")
_SYS_INPUT_NAMES = {
    "hyphenation": "hyphenate", "letterSpacing": "tracking", "footnotes": "footnotes", "crossrefs": "crossrefs",
    "pageNumbers": "page_numbers", "verseNumbers": "verse_numbers", "dropCaps": "drop_caps",
}

# Typst's last-resort face, built into the compiler.
BUILT_IN_FONT = "Libertinus Serif"
# The bundled face for a language (public/fonts has the same families as WOFF2
# for the screen; scripts/vendor-fonts.py writes both). Keys are primary
# language subtags, two letters where one exists.
LANGUAGE_FONTS = {
    "ta": "Noto Serif Tamil",
    "hi": "Noto Serif Devanagari", "mr": "Noto Serif Devanagari", "ne": "Noto Serif Devanagari",
    "sa": "Noto Serif Devanagari",
    "bn": "Noto Serif Bengali", "as": "Noto Serif Bengali",
    "te": "Noto Serif Telugu", "kn": "Noto Serif Kannada", "ml": "Noto Serif Malayalam",
    "gu": "Noto Serif Gujarati", "pa": "Noto Serif Gurmukhi", "or": "Noto Serif Oriya",
    "ur": "Noto Nastaliq Urdu", "el": "Gentium Plus", "he": "Ezra SIL",
}
_THREE_LETTER = {
    "tam": "ta", "hin": "hi", "mar": "mr", "nep": "ne", "san": "sa", "ben": "bn", "asm": "as",
    "tel": "te", "kan": "kn", "mal": "ml", "guj": "gu", "pan": "pa", "ori": "or", "ory": "or",
    "urd": "ur", "ell": "el", "grc": "el", "heb": "he", "hbo": "he", "eng": "en",
}
# Languages Typst hyphenates by itself (the patterns its compiler carries).
# Indic scripts are not among them: probed on 2026-12-03, Typst 0.15.1 breaks
# none of ml, ta, hi, mr, bn, as, te, kn, gu, pa, or, ne, sa (and for Malayalam
# its "auto" setting made one stray break, "ദൈ-വം", and no other). For those
# Bridge marks the syllable boundaries itself (tc_ai_bridge/indic_syllables.py)
# and Typst's own hyphenation is switched off.
SYLLABLE_BREAK_LANGUAGES = frozenset({"ta", "ml", "te", "kn", "gu", "or", "hi", "mr", "ne", "sa", "bn", "as", "pa"})
# Scripts written under a head line, which letter spacing would cut into
# pieces, and Urdu, whose letters join.
NO_LETTER_SPACING = frozenset({"hi", "mr", "ne", "sa", "bn", "as", "pa", "ur", "ar", "fa"})
BUILT_IN_HYPHENATION = frozenset({
    "af", "be", "bg", "ca", "cs", "da", "de", "el", "en", "es", "et", "fi", "fr", "hr", "hu",
    "is", "it", "ka", "ku", "la", "lt", "mn", "nb", "nl", "nn", "no", "pl", "pt", "ru", "sk",
    "sl", "sq", "sr", "sv", "tk", "tr", "uk",
})

# Warnings the styles are known to raise on every book and that say nothing
# about this one.
_QUIET_WARNINGS = ("will likely become a keyword", "no whitespace before raw text")
_UNSETTLED = ("did not converge", "did not stabilize")


def primary_language(code: Any) -> str:
    """`ta-IN` -> `ta`, `tam` -> `ta`. "" for a code that is not one."""
    head = str(code or "").strip().lower().replace("_", "-").split("-", 1)[0]
    if not head.isalpha() or not 2 <= len(head) <= 3:
        return ""
    return _THREE_LETTER.get(head, head)


def _frozen_helper_candidates() -> list[Path]:
    executable = Path(sys.executable).resolve()
    extension = ".exe" if os.name == "nt" else ""
    candidates = [executable.with_name(f"{HELPER_BINARY_NAME}{extension}")]
    # Tauri's build output strips the target triple; a developer may run the
    # suffixed artifact in src-tauri/binaries directly (as usfm_adapter does).
    if executable.name.startswith("bridge-engine"):
        suffix = executable.name[len("bridge-engine"):]
        candidates.append(executable.with_name(f"{HELPER_BINARY_NAME}{suffix}"))
    return list(dict.fromkeys(candidates))


def helper_command() -> Optional[list[str]]:
    """How to start the print preview helper, or None when it is not there."""
    override = os.getenv(HELPER_OVERRIDE_ENV, "").strip()
    if override:
        path = Path(override).expanduser().resolve()
        return [str(path)] if path.is_file() else None
    if getattr(sys, "frozen", False):
        for candidate in _frozen_helper_candidates():
            if candidate.is_file():
                return [str(candidate)]
        return None
    if HELPER_SCRIPT.is_file() and find_spec("typst") is not None:
        return [sys.executable, str(HELPER_SCRIPT)]
    return None


def templates_root() -> Path:
    """The style files, in source and PyInstaller modes."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS) / "print_templates"
    return Path(__file__).resolve().parent / "print_templates"


def bundled_fonts_dir() -> Path:
    return bundled_resources_root() / "fonts" / "print"


def require_helper() -> list[str]:
    """The helper's command, or the reason a preview cannot be made here."""
    command = helper_command()
    if command is None:
        raise ProjectError(
            "Print preview is not available: its helper program was not found beside the engine."
            if getattr(sys, "frozen", False)
            else "Print preview is not available: the 'typst' package is not installed in this environment."
        )
    return command


def _run_helper(job_file: Path, *, timeout: float, attach: Any = None) -> tuple[int, str]:
    """Run the helper on one job file. Returns its exit code and the last line
    it wrote to stderr; its answer is in the job's result file."""
    command = require_helper()
    environment = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
    process = subprocess.Popen(  # noqa: S603 - a fixed helper and a file Bridge wrote
        [*command, str(job_file)], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, env=environment,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if attach is not None:
        attach(process)
    try:
        _out, err = process.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        jobs.end_process_tree(process)
        raise ProjectError("The print preview took too long and was stopped.") from None
    lines = [line.strip() for line in err.decode("utf-8", "replace").splitlines() if line.strip()]
    return process.returncode, (lines[-1] if lines else "")


def _read_result(path: Path, returncode: int, last_error: str) -> dict[str, Any]:
    try:
        result = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise ProjectError(
            f"The print preview helper stopped without an answer (exit {returncode})"
            + (f": {last_error}" if last_error else ".")
        ) from None
    if not isinstance(result, dict):
        raise ProjectError("The print preview helper gave an answer Bridge cannot read.")
    return result


def _clear_folder(path: Path) -> None:
    """Empty a run folder. A page the dialog was just reading may still be
    open for an instant on Windows, so a refusal is tried again briefly."""
    for attempt in range(6):
        try:
            if path.exists():
                shutil.rmtree(path)
            return
        except OSError:
            if attempt == 5:
                raise
            time.sleep(0.15)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


class PrintPreviewService:
    def __init__(self, engine: Any) -> None:
        self.engine = engine
        self.jobs = jobs.PrintPreviewJobManager()
        self._run_folder: Optional[Path] = None   # of the newest preview
        self._fonts_lock = threading.RLock()
        self._fonts_cache: Optional[tuple[tuple[Any, ...], dict[str, Any]]] = None
        self._fonts_thread: Optional[threading.Thread] = None
        self._fonts_error = ""

    # -- what the open project gives --------------------------------------

    def _key(self) -> str:
        engine = self.engine
        return str(getattr(engine, "_reference_key", "") or "") or hashlib.sha1(
            str(Path(engine.project.path).resolve().parent).encode("utf-8")).hexdigest()[:20]

    def _data_root(self) -> Path:
        return Path(self.engine.settings.path).parent

    def _book_folder(self) -> Path:
        book = run_folder_name(str(self.engine.project.book_id or "book").upper())
        return self._data_root() / "print-preview" / run_folder_name(self._key()) / book

    def _language(self) -> str:
        target = self.engine.project.manifest.get("target_language", {})
        return primary_language(target.get("id") if isinstance(target, dict) else "")

    def _book_source(self) -> BookSource:
        """The open book as the reader shows it, read now. Gathered on the
        dispatcher's thread, inside `printPreview.start`: the preview is of the
        text as it stood at the click, and no other request can change the
        project while this one is being answered."""
        engine = self.engine
        project = engine.project
        headers, _stored = engine._book_header_lines()
        chapters: list[ChapterSource] = []
        for chapter in project.chapters():
            verses = project.verses(chapter)
            headings = project.chapter_headings(chapter)
            chapters.append(ChapterSource(
                number=str(chapter),
                verses=tuple((str(verse), project.target_verse_text(chapter, verse)) for verse in verses),
                headings={str(key): list(value) for key, value in (headings or {}).items()},
                openers=engine._paragraph_openers(chapter, verses, headings),
            ))
        return BookSource(
            book_id=str(project.book_id or "").upper(),
            headers=tuple(dict(line) for line in headers),
            chapters=tuple(chapters),
            fallback_title=str(project.summary.book_name or ""),
        )

    # -- options ----------------------------------------------------------

    def _options(self, params: dict[str, Any]) -> tuple[dict[str, Any], dict[str, str]]:
        """The options a preview will use, and the ones that had to be turned
        off with the reason for each."""
        options = dict(OPTION_DEFAULTS)
        raw_columns = params.get("columns", options["columns"])
        if raw_columns in (1, "1", "single"):
            options["columns"] = 1
        elif raw_columns in (2, "2", "double"):
            options["columns"] = 2
        else:
            raise ProjectError("columns must be 1 or 2.")
        paper = str(params.get("paper", options["paper"]) or "").strip().lower()
        if paper not in PAPERS:
            raise ProjectError("paper must be 'a4' or 'letter'.")
        options["paper"] = paper
        font = str(params.get("font") or "").strip()
        if len(font) > 120 or "|" in font or any(ord(char) < 32 for char in font):
            raise ProjectError("That is not a font name.")
        options["font"] = font
        size = params.get("fontSize", options["fontSize"])
        if isinstance(size, bool) or not isinstance(size, (int, float)) or not MIN_FONT_SIZE <= size <= MAX_FONT_SIZE:
            raise ProjectError(f"fontSize must be {MIN_FONT_SIZE:g} to {MAX_FONT_SIZE:g} points.")
        # Half points only: what the dialog's stepper offers.
        options["fontSize"] = round(float(size) / FONT_SIZE_STEP) * FONT_SIZE_STEP
        for name in _SWITCHES:
            value = params.get(name, options[name])
            if not isinstance(value, bool):
                raise ProjectError(f"{name} must be true or false.")
            options[name] = value
        mark = str(params.get("hyphenMark", options["hyphenMark"]) or "")
        if mark not in HYPHEN_MARKS:
            raise ProjectError("hyphenMark must be 'hyphen' or 'none'.")
        options["hyphenMark"] = mark
        unavailable = self._unavailable()
        for name in ("hyphenation", "letterSpacing"):
            if name in unavailable:
                options[name] = False
        return options, unavailable

    def _unavailable(self) -> dict[str, str]:
        """What this project's language cannot have, each with its reason."""
        language = self._language()
        reasons: dict[str, str] = {}
        if language in BUILT_IN_HYPHENATION:
            reasons["hyphenMark"] = "For this language the typesetter always draws a hyphen at a break."
        elif language not in SYLLABLE_BREAK_LANGUAGES:
            reasons["hyphenation"] = (
                "Bridge has no word-breaking rule for this project's language."
                if language else "The project does not say which language it is in."
            )
        if language in NO_LETTER_SPACING:
            reasons["letterSpacing"] = "Letter spacing would break this script's joined letters or head line."
        return reasons

    def _break_mark(self, options: dict[str, Any]) -> str:
        """The character Bridge puts at a syllable boundary, or "" when the
        typesetter hyphenates this language itself or nothing is to break."""
        if not options["hyphenation"] or self._language() not in SYLLABLE_BREAK_LANGUAGES:
            return ""
        return HYPHEN_MARKS[options["hyphenMark"]]

    def _font_stack(self, chosen: str) -> list[str]:
        stack = [chosen, LANGUAGE_FONTS.get(self._language(), ""), BUILT_IN_FONT]
        return list(dict.fromkeys(name for name in stack if name))

    def _sys_inputs(self, options: dict[str, Any]) -> dict[str, str]:
        inputs = {
            "columns": str(options["columns"]),
            "paper": PAPERS[options["paper"]],
            "lang": self._language() or "en",
            "fonts": "|".join(self._font_stack(options["font"])),
            "text_size": f"{options['fontSize']:g}",
        }
        for name in _SWITCHES:
            inputs[_SYS_INPUT_NAMES[name]] = "1" if options[name] else "0"
        # The typesetter's own hyphenation is for the languages it has
        # patterns for. Elsewhere the breaks are the ones Bridge marked.
        if self._language() not in BUILT_IN_HYPHENATION:
            inputs["hyphenate"] = "0"
        return inputs

    # -- the preview ------------------------------------------------------

    def start(self, params: dict[str, Any]) -> dict[str, Any]:
        engine = self.engine
        engine._require_project()
        require_helper()  # said before any work, as an answer the dialog can show
        options, unavailable = self._options(params or {})
        book = emit_book(self._book_source(), breaks=self._break_mark(options))
        folder = self._book_folder()
        job_file = folder / "job.json"
        result_file = folder / "result.json"
        packages = templates_root() / "packages"
        job_spec = {
            "mode": "compile", "main": str(folder / "main.typ"), "root": str(folder),
            "fontPaths": [str(path) for path in (bundled_fonts_dir(), self._fonts_dir()) if path.is_dir()],
            "ignoreSystemFonts": False,
            "sysInputs": self._sys_inputs(options),
            # Typst packages are found here and nowhere else; a download, if a
            # style ever asked for one, would land in the run folder.
            "packagePath": str(folder / "templates" / "packages") if packages.is_dir() else "",
            "packageCachePath": str(folder / "package-cache"),
            "pagesDir": str(folder / "pages"), "pdf": str(folder / "preview.pdf"),
            "result": str(result_file),
        }

        def prepare() -> None:
            _clear_folder(folder)
            shutil.copytree(templates_root(), folder / "templates")
            (folder / "pages").mkdir(parents=True, exist_ok=True)
            (folder / "main.typ").write_text(book.source, encoding="utf-8")
            job_file.write_text(json.dumps(job_spec, ensure_ascii=False), encoding="utf-8")

        def work(job: jobs.PrintPreviewJob) -> dict[str, Any]:
            returncode, last_error = _run_helper(job_file, timeout=COMPILE_TIMEOUT_SECONDS, attach=job.attach)
            if job.cancelled():
                raise jobs.PrintPreviewCancelled()
            result = _read_result(result_file, returncode, last_error)
            if not result.get("ok"):
                detail = str(result.get("error") or "the page styles could not be compiled")
                hints = [str(hint) for hint in result.get("hints") or [] if str(hint).strip()]
                raise ProjectError(
                    f"The pages could not be set: {detail}" + (f" ({hints[0]})" if hints else "")
                )
            return {
                "pages": int(result.get("pages") or 0),
                "pageWidth": result.get("pageWidth"), "pageHeight": result.get("pageHeight"),
                "typesetting": self._typesetting_notes(result.get("warnings") or []),
                "compileSeconds": result.get("seconds"),
            }

        summary = {
            "bookId": str(engine.project.book_id or "").upper(),
            "bookName": str(engine.project.summary.book_name or ""),
            "projectPath": str(engine.project.path),
            "options": options, "unavailable": unavailable,
            "fonts": self._font_stack(options["font"]),
            "chapters": book.chapters, "verses": book.verses,
            "notices": [dict(notice) for notice in book.notices],
            "pages": 0, "pageWidth": None, "pageHeight": None, "typesetting": [],
        }
        try:
            snapshot = self.jobs.start(summary, work, before=prepare)
        except OSError as exc:
            raise ProjectError(f"The print preview folder could not be prepared: {exc}") from exc
        self._run_folder = folder
        return snapshot

    @staticmethod
    def _typesetting_notes(warnings: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """What the typesetter said that a reviewer should know, in plain
        words. Its own wording is kept as the detail."""
        notes: list[dict[str, Any]] = []
        unsettled = 0
        for warning in warnings:
            message = str(warning.get("message") or "")
            count = int(warning.get("count") or 1)
            if any(quiet in message for quiet in _QUIET_WARNINGS):
                continue
            if any(mark in message for mark in _UNSETTLED):
                unsettled += count
            elif "unknown font family" in message:
                notes.append({
                    "code": "font", "count": count, "detail": message,
                    "message": "A chosen font was not found; the next font in the list was used.",
                })
            else:
                notes.append({"code": "typesetter", "count": count, "detail": message, "message": message})
        if unsettled:
            notes.insert(0, {
                "code": "unsettled", "count": unsettled, "detail": "",
                "message": "The page layout did not fully settle: a note or a running head may sit on a "
                           "neighbouring page.",
            })
        return notes[:12]

    def status(self, job_id: str = "") -> dict[str, Any]:
        return self.jobs.status(job_id)

    def cancel(self, job_id: str = "") -> dict[str, Any]:
        return self.jobs.cancel(job_id)

    def _finished(self, job_id: str) -> tuple[jobs.PrintPreviewJob, Path]:
        job = self.jobs.job(job_id)
        folder = self._run_folder
        if job.state != "succeeded" or folder is None:
            raise ProjectError("The print preview is not ready yet." if job.state not in jobs.TERMINAL_STATES
                               else "That print preview did not finish; refresh it.")
        return job, folder

    def page(self, job_id: str, number: Any) -> dict[str, Any]:
        job, folder = self._finished(job_id)
        try:
            page = int(number)
        except (TypeError, ValueError):
            raise ProjectError("page must be a page number.") from None
        total = int(job.result.get("pages") or 0)
        if not 1 <= page <= total:
            raise ProjectError(f"The preview has pages 1 to {total}.")
        try:
            svg = (folder / "pages" / f"page-{page:04d}.svg").read_text(encoding="utf-8")
        except OSError as exc:
            raise ProjectError(f"Page {page} of the preview could not be read: {exc}") from exc
        return {"jobId": job.id, "page": page, "pages": total, "svg": svg}

    def save_pdf(self, job_id: str, output_path: Any) -> dict[str, Any]:
        """Copy the PDF that was made with the pages. It is the same layout
        run, so the file is the preview the reviewer saw, not a second one."""
        job, folder = self._finished(job_id)
        target = str(output_path or "").strip()
        if not target:
            raise ProjectError("outputPath is required.")
        source = folder / "preview.pdf"
        destination = Path(target)
        try:
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, destination)
        except OSError as exc:
            raise ProjectError(f"The PDF could not be saved: {exc}") from exc
        return {"written": True, "path": str(destination), "pages": int(job.result.get("pages") or 0),
                "bytes": destination.stat().st_size}

    # -- fonts ------------------------------------------------------------

    def _fonts_dir(self) -> Path:
        return self._data_root() / "fonts"

    def _added_files(self) -> list[Path]:
        folder = self._fonts_dir()
        if not folder.is_dir():
            return []
        return sorted(
            (path for path in folder.iterdir() if path.is_file() and path.suffix.lower() in FONT_EXTENSIONS),
            key=lambda path: path.name.lower(),
        )

    def _fonts_stamp(self) -> tuple[Any, ...]:
        def listing(folder: Path) -> tuple[Any, ...]:
            if not folder.is_dir():
                return ()
            return tuple(sorted(
                (path.name, path.stat().st_size, path.stat().st_mtime_ns)
                for path in folder.iterdir() if path.is_file()
            ))
        return (str(bundled_fonts_dir()), listing(bundled_fonts_dir()), listing(self._fonts_dir()))

    def _scan(self, font_paths: list[Path], *, system: bool, embedded: bool) -> list[dict[str, Any]]:
        """Ask the helper which fonts Typst sees. It reads no project."""
        folder = self._data_root() / "print-preview" / "fonts-scan" / f"{os.getpid()}-{threading.get_ident()}"
        folder.mkdir(parents=True, exist_ok=True)
        job_file, result_file = folder / "job.json", folder / "result.json"
        try:
            job_file.write_text(json.dumps({
                "mode": "fonts", "fontPaths": [str(path) for path in font_paths],
                "includeSystemFonts": system, "includeEmbeddedFonts": embedded, "result": str(result_file),
            }), encoding="utf-8")
            returncode, last_error = _run_helper(job_file, timeout=FONT_SCAN_TIMEOUT_SECONDS)
            result = _read_result(result_file, returncode, last_error)
        finally:
            shutil.rmtree(folder, ignore_errors=True)
        if not result.get("ok"):
            raise ProjectError(f"The fonts could not be listed: {result.get('error') or 'unknown reason'}")
        return [font for font in result.get("fonts") or [] if isinstance(font, dict)]

    def _grouped(self, fonts: list[dict[str, Any]]) -> dict[str, Any]:
        bundled_root = str(bundled_fonts_dir().resolve()).lower()
        added_root = str(self._fonts_dir().resolve()).lower()
        bundled: set[str] = set()
        system: set[str] = set()
        added: dict[tuple[str, str], None] = {}
        for font in fonts:
            family = str(font.get("family") or "").strip()
            path = str(font.get("path") or "")
            if not family or family.endswith(" Math"):
                continue
            where = str(Path(path).resolve()).lower() if path else ""
            if not path or where.startswith(bundled_root):
                bundled.add(family)   # no path: built into the compiler
            elif where.startswith(added_root):
                added[(family, Path(path).name)] = None
            else:
                system.add(family)
        return {
            "bundled": sorted(bundled, key=str.lower),
            "added": [{"family": family, "file": file} for family, file in sorted(added, key=lambda item: item[0].lower())],
            "system": sorted(system - bundled - {family for family, _file in added}, key=str.lower),
        }

    def _load_fonts(self, stamp: tuple[Any, ...]) -> None:
        try:
            fonts = self._scan([bundled_fonts_dir(), self._fonts_dir()], system=True, embedded=True)
            grouped = self._grouped(fonts)
            error = ""
        except Exception as exc:  # noqa: BLE001 - the list is a convenience; the reason is shown
            grouped, error = None, str(exc) or type(exc).__name__
        with self._fonts_lock:
            if grouped is not None:
                self._fonts_cache = (stamp, grouped)
            self._fonts_error = error
            self._fonts_thread = None

    def fonts(self) -> dict[str, Any]:
        """The fonts a preview can be set in, in three groups. Listing the
        installed ones takes a few seconds the first time, so it runs beside
        the dispatcher: `loading` is true until it is done, and the dialog
        asks again."""
        self.engine._require_project()
        stamp = self._fonts_stamp()
        language = self._language()
        automatic = {"family": LANGUAGE_FONTS.get(language, BUILT_IN_FONT), "language": language}
        with self._fonts_lock:
            cached = self._fonts_cache
            if cached is not None and cached[0] == stamp:
                return {"loading": False, "error": "", "automatic": automatic, **cached[1]}
            if self._fonts_thread is None and helper_command() is not None:
                self._fonts_error = ""
                self._fonts_thread = threading.Thread(
                    target=self._load_fonts, args=(stamp,), name="bridge-print-fonts", daemon=True)
                self._fonts_thread.start()
            loading = self._fonts_thread is not None
            error = self._fonts_error if not loading else ""
        if not loading and not error:
            error = "Print preview is not available here, so its fonts cannot be listed."
        return {
            "loading": loading, "error": error, "automatic": automatic,
            "bundled": [], "system": [],
            "added": [{"family": "", "file": path.name} for path in self._added_files()],
        }

    def add_font(self, source_path: Any) -> dict[str, Any]:
        """Keep a font file for this computer. It is copied, never moved, and
        kept only if Typst can read it."""
        source = Path(str(source_path or "").strip())
        if not str(source_path or "").strip() or not source.is_file():
            raise ProjectError("Choose a font file.")
        extension = source.suffix.lower()
        if extension in WEB_FONT_EXTENSIONS:
            raise ProjectError(
                f"{source.name} is a web font. Print preview needs the .ttf or .otf file of the same font.")
        if extension not in FONT_EXTENSIONS:
            raise ProjectError("A font file ends in .ttf, .otf, .ttc or .otc.")
        if source.stat().st_size > MAX_FONT_BYTES:
            raise ProjectError(f"{source.name} is larger than a font file should be; it was not added.")
        folder = self._fonts_dir()
        destination = folder / source.name
        if destination.exists():
            if _sha256(destination) == _sha256(source):
                families = self._families_of(destination.parent, only=destination.name)
                return {"added": False, "file": destination.name, "families": families,
                        "message": f"{destination.name} was already added."}
            raise ProjectError(
                f"A different font file named {source.name} was added earlier. Remove it first, or rename this one.")
        incoming = folder / ".incoming"
        try:
            shutil.rmtree(incoming, ignore_errors=True)
            incoming.mkdir(parents=True, exist_ok=True)
            staged = incoming / source.name
            shutil.copyfile(source, staged)
            families = self._families_of(incoming)
            if not families:
                raise ProjectError(f"{source.name} is not a font file Typst can read; it was not added.")
            os.replace(staged, destination)
        except OSError as exc:
            raise ProjectError(f"The font could not be added: {exc}") from exc
        finally:
            shutil.rmtree(incoming, ignore_errors=True)
        return {"added": True, "file": destination.name, "families": families,
                "message": f"Added {', '.join(families)}."}

    def _families_of(self, folder: Path, *, only: str = "") -> list[str]:
        fonts = self._scan([folder], system=False, embedded=False)
        return sorted({
            str(font.get("family") or "") for font in fonts
            if font.get("family") and (not only or Path(str(font.get("path") or "")).name == only)
        }, key=str.lower)

    def remove_font(self, file_name: Any) -> dict[str, Any]:
        """Remove a font the user added. Only a file name is accepted, and
        only one in the fonts folder: bundled and installed fonts are not
        Bridge's to delete."""
        name = str(file_name or "").strip()
        if not name or name != Path(name).name or name in {".", ".."}:
            raise ProjectError("Name the font file to remove.")
        target = self._fonts_dir() / name
        if not target.is_file() or target.suffix.lower() not in FONT_EXTENSIONS:
            raise ProjectError(f"{name} is not a font that was added here.")
        try:
            target.unlink()
        except OSError as exc:
            raise ProjectError(f"The font could not be removed: {exc}") from exc
        return {"removed": True, "file": name}
