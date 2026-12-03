"""Builders for the print preview tests (#532): a small book with the things
a preview has to draw, imported the way a reviewer's book is, and the wait on
a preview job.

Shared here so no test module imports another (CLAUDE.md rule 2, #74)."""
from __future__ import annotations

import hashlib
import time
from pathlib import Path
from typing import Any

from tc_ai_bridge.print_typst import BookSource, ChapterSource
from tc_ai_bridge.project_import import import_source
from tc_ai_bridge.usfm_parser import opening_paragraphs, parse_usfm, read_usfm_text
from tests.support.projects import call
from tests.support.waits import job_timeout

# Characters Typst markup gives a meaning to. In a verse they are text.
TORTURE = 'Price $5 #1 a*b snake_case user@host <tag> [x] ] alone // not a comment ~ -- ... "quoted"'

# Two psalms: an introduction, a section heading, poetry at two levels, a
# stanza break, a footnote with parts, a cross-reference, a divine-name span, a
# bridged verse holding the torture text, and a title before verse 1.
PSALMS_USFM = (
    "\\id PSA Test Psalms\n"
    "\\h Psalms\n"
    "\\toc1 The Book of Psalms\n"
    "\\mt1 The Psalms\n"
    "\\is Introduction\n"
    "\\ip The book of \\bk Psalms\\bk* is a hymn book.\n"
    "\\c 1\n"
    "\\s The two ways\n"
    "\\q1\n"
    "\\v 1 Blessed is the man\\f + \\fr 1:1 \\ft Or \\fq happy\\f*\n"
    "\\q2 who walks not in the counsel of the wicked,\n"
    "\\q1\n"
    "\\v 2 but his delight is in the law of the \\nd Lord\\nd*.\\x - \\xo 1:2 \\xt Jos 1:8\\x*\n"
    "\\b\n"
    "\\q1\n"
    f"\\v 3-4 He is like a tree. {TORTURE}\n"
    "\\c 2\n"
    "\\d A psalm of David.\n"
    "\\p\n"
    "\\v 1 Why do the nations rage?\n"
    "\\v 2 The kings of the earth set themselves.\n"
)


def import_book(root: Path, usfm: str = PSALMS_USFM, *, file_name: str = "19-PSA.sfm",
                language_id: str = "en", language_name: str = "English") -> Path:
    """Import one USFM book as a Bridge project and return its folder."""
    root.mkdir(parents=True, exist_ok=True)
    source = root / file_name
    source.write_text(usfm, encoding="utf-8")
    result = import_source(source, root / "projects", {
        "languageId": language_id, "languageName": language_name, "languageDirection": "ltr",
        "projectName": "Print preview test", "bibleName": "Test Bible",
    })
    return Path(result["primaryProjectPath"])


def book_source_from_usfm(path: Path) -> BookSource:
    """A `BookSource` straight from a USFM file, through Bridge's own parser,
    for tests of the emitter that need a whole real book and no project."""
    text = read_usfm_text(path)
    parsed = parse_usfm(text)
    chapters = []
    for number in parsed.chapters:
        verses = [(verse.verse, verse.text) for verse in parsed.verses if verse.chapter == number]
        headings: dict[str, list[dict[str, str]]] = {}
        for heading in parsed.headings:
            if heading.chapter == number:
                headings.setdefault(heading.verse, []).append({"tag": heading.tag, "text": heading.text})
        wanted = [verses[0][0], *[key for key in headings if key != verses[0][0]]] if verses else []
        chapters.append(ChapterSource(
            number=number, verses=tuple(verses), headings=headings,
            openers=opening_paragraphs(text, number, wanted) if wanted else {},
        ))
    return BookSource(
        book_id=parsed.book_code,
        headers=tuple({"tag": header.tag, "content": header.content} for header in parsed.headers),
        chapters=tuple(chapters),
    )


def wait_for_preview(engine: Any, job_id: str, timeout: float = 60.0) -> dict[str, Any]:
    deadline = time.monotonic() + job_timeout(timeout)
    while time.monotonic() < deadline:
        snapshot = call(engine, "printPreview.status", {"jobId": job_id})["result"]
        if snapshot["state"] in {"succeeded", "failed", "cancelled"}:
            return snapshot
        time.sleep(0.05)
    raise AssertionError(f"print preview {job_id} did not finish")


def folder_digest(root: Path) -> str:
    """One hash over every file under `root` (path and bytes), to show a
    folder was not written to. Two things are left out, because after an open
    the engine's own background passes write them whatever a test does next
    (checked 2026-12-03: they change with no preview made, and a preview
    changes nothing beside them): the SQLite files (Language QA's scan cache)
    and `passageSemantic/` (the semantic runtime's database and the backup
    manifests its migrations leave). Everything a reviewer would call the
    project is in: Scripture, headings, headers, alignment, manifest, the
    preserved source, `.bridge/`."""
    digest = hashlib.sha256()
    for path in sorted(item for item in root.rglob("*") if item.is_file()):
        if ".sqlite3" in path.name or "passageSemantic" in path.parts:
            continue
        digest.update(str(path.relative_to(root)).encode("utf-8"))
        digest.update(path.read_bytes())
    return digest.hexdigest()
