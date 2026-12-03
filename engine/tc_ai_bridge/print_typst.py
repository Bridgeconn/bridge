"""Typst source for a print preview of one book (#532).

Bridge's own emitter: the stored text of a book in, a Typst document out, for
the styles in `engine/print_templates/`. It takes nothing from Bible Glyph's
Python (that converter reads USFM with a second parser and writes verse text
straight into Typst markup); it speaks the same function vocabulary as Glyph's
style file (`#p[..]`, `#q(1em)[..]`, `#s(1)[..]`, `#f[..]`, `#wj[..]`), so that
file works unchanged.

It works in two steps, with a plain-data **print document** between them:

    BookSource --build_document--> print document --emit_document--> Typst

The print document is blocks (paragraphs, headings, chapter starts, breaks) of
runs (text with its marker styles, verse numbers, notes): what the book says,
with the reading order settled, before any Typst is written. It is never
Scripture and it is kept nowhere: it lives for one call.

What this module deliberately does not do:

- **It parses no USFM** (CLAUDE.md gotcha 14). A verse, a heading and a header
  line each go through `usfm_verse.lift_verse`, and everything here works on
  what that returns: plain text, paragraph marks, style spans and notes.
- **It reads no project and writes nothing.** The caller hands it a
  `BookSource`; `print_preview_service` builds that from the open project.
- **No text enters Typst markup.** Every run of text is written as a Typst
  string literal (`#"...";`), where only `\\` and `"` mean anything. A verse
  holding `$ # * @ ]` or `//` prints those characters; it cannot break the
  compile or run code. Glyph's converter has no such guard.
- **It puts break marks nowhere but the Typst.** Where a long word in an
  Indic script may be broken at a line's end (`indic_syllables`) is written
  into the string literals as they are emitted. The print document and the
  project never hold a soft hyphen or a zero-width space from here.

Reading order is the reader's (`src/lib/utils/verseLines.ts`): a verse opens
in the paragraph the verses before it last started; the markers no stored
verse holds (before a chapter's first verse, after a heading) come in as
`openers`. A paragraph mark with nothing after it belongs to the next verse.

What the stored text does not hold is not drawn, and `notices` says so where
it can be seen: table rows come out as plain lines, pictures and alternate
numbers are left out. Sidebars and chapter labels (`\\cl`, `\\cd`, `\\cp`) are
lost before this point and cannot even be counted; the dialog says that once.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from .indic_syllables import with_breaks
from .usfm_verse import LiftedVerse, dropped_content_markers, lift_verse

# Paragraph markers Glyph's styles define as `#name[content]`.
_PLAIN_PARAGRAPHS = frozenset({
    "p", "m", "po", "cls", "pr", "pc", "pm", "pmo", "pmc", "pmr", "lit", "nb",
    "qr", "qc", "qa", "qd", "lh", "lf", "d",
    "ip", "ipi", "im", "imi", "ipq", "imq", "ipr", "ipc", "iex", "ie", "iot",
})
# ... and as `#name(<level>em)[content]`.
_LEVELLED_PARAGRAPHS = frozenset({"pi", "q", "qm", "mi", "ph", "li", "lim", "iq", "ili", "io"})
# Headings: `#name(<level>)[content]`, and the ones with no level. The value
# is the Typst function; `is` has another name there (see bridge_layout.typ).
_LEVELLED_HEADINGS = {"s": "s", "ms": "ms", "mte": "mte", "imt": "imt", "imte": "imte", "is": "isec"}
_PLAIN_HEADINGS = frozenset({"mr", "r", "sr", "sp", "d"})
# A blank line: a stanza break, a break in an introduction.
_BREAKS = frozenset({"b", "ib"})
# A table row. Its cells are not in the stored text (`\tc1` is an opener that
# never closes, so the reader has no cell boundaries); the row is a plain line.
_TABLE_ROW = "tr"

# Character styles Glyph's styles define as `#name[content]`.
_INLINE_STYLES = frozenset({
    "add", "addpn", "bd", "bdit", "bk", "dc", "em", "ior", "iqt", "it", "jmp", "k",
    "nd", "no", "ord", "pn", "png", "pro", "qac", "qs", "qt", "rb", "sc", "sig",
    "sls", "sup", "tl", "w", "wa", "wg", "wh", "wj",
})
_FOOTNOTE_PARTS = frozenset({"fr", "ft", "fq", "fqa", "fk", "fl", "fw", "fp", "fv", "fdc", "fm"})
_XREF_PARTS = frozenset({"xo", "xt", "xk", "xq", "xta", "xop", "xot", "xnt", "xdc"})

# Header lines that are not printed and say nothing about the title.
_SILENT_HEADERS = frozenset({"id", "usfm", "ide", "sts", "rem", "cl"})

_WHITESPACE = re.compile(r"\s+")
_LEVEL = re.compile(r"^([a-z]+)([0-9]*)$")
# Characters a string literal cannot carry as they are, apart from the two
# that are escaped: controls other than the whitespace already collapsed.
_CONTROLS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

_NOTICE_TEXT = {
    "table": "Table rows are shown as plain lines, with no columns.",
    "fig": "Pictures are left out.",
    "alternate-number": "Alternate chapter and verse numbers are left out.",
    "rq": "Inline quotation references are left out.",
    "paragraph": "A paragraph marker the preview has no style for is set as an ordinary paragraph.",
    "heading": "A heading marker the preview has no style for is set as a section heading.",
    "markup": "The markup of this text has a problem; it is shown as best it can be.",
}
_DROPPED = {"fig": "fig", "va": "alternate-number", "vp": "alternate-number",
            "ca": "alternate-number", "cp": "alternate-number", "rq": "rq"}

# The verse key the importer gives text that stands before verse 1.
FRONT_KEY = "front"
DEFAULT_PARAGRAPH = "p"


@dataclass(frozen=True)
class ChapterSource:
    """One chapter as the project stores it."""
    number: str
    # (verse key, stored verse string) in reading order. Keys are strings and
    # are never assumed to be numbers: "3-4", "5a" and "front" are real.
    verses: tuple[tuple[str, str], ...]
    # verse key -> [{"tag": "s", "text": "..."}], the headings it introduces.
    headings: dict[str, list[dict[str, str]]] = field(default_factory=dict)
    # verse key -> the paragraph marker it opens in, where no stored verse says.
    openers: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class BookSource:
    """One book: its header lines and its chapters."""
    book_id: str
    # [{"tag": "h", "content": "..."}] in source order, as `headers.json` has them.
    headers: tuple[dict[str, str], ...]
    chapters: tuple[ChapterSource, ...]
    # The name to print when the book has no \mt, \toc or \h line.
    fallback_title: str = ""


@dataclass(frozen=True)
class EmittedBook:
    source: str
    # [{"code", "message", "count", "first", "detail"}], most frequent first.
    notices: tuple[dict[str, Any], ...]
    chapters: int
    verses: int
    has_introduction: bool


def text_literal(text: str) -> str:
    """`text` as a Typst string literal for code mode: `"..."`. Only the
    backslash and the double quote mean anything inside one."""
    cleaned = _CONTROLS.sub("", text)
    return '"' + cleaned.replace("\\", "\\\\").replace('"', '\\"') + '"'


def text_run(text: str) -> str:
    """`text` as an embedded string expression for markup: `#"...";`. The
    semicolon ends the expression, so whatever follows is not read as part of
    it."""
    return "#" + text_literal(text) + ";"


def split_marker(tag: str) -> tuple[str, int]:
    """`q2` -> ("q", 2); `s` -> ("s", 1). A tag is a marker name already taken
    out of the USFM by the reader, so this is string work, not parsing."""
    match = _LEVEL.match(str(tag or "").strip().lower())
    if not match:
        return str(tag or "").strip().lower(), 1
    return match.group(1), int(match.group(2)) if match.group(2) else 1


class _Notices:
    def __init__(self) -> None:
        self._found: dict[str, dict[str, Any]] = {}

    def add(self, code: str, where: str, detail: str = "") -> None:
        entry = self._found.get(code)
        if entry is None:
            entry = {"code": code, "message": _NOTICE_TEXT[code], "count": 0, "first": where, "detail": detail}
            self._found[code] = entry
        entry["count"] += 1

    def listed(self) -> list[dict[str, Any]]:
        return sorted(self._found.values(), key=lambda item: (-item["count"], item["code"]))


def _text(text: str, styles: tuple[str, ...] = ()) -> dict[str, Any]:
    run: dict[str, Any] = {"t": "text", "text": text}
    if styles:
        run["styles"] = list(styles)
    return run


def _trimmed(runs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The runs with the whitespace at the two ends of the whole run dropped.
    Trimming happens here, after splitting, so the space between a styled word
    and the next word is never lost."""
    runs = [dict(run) for run in runs]
    if runs and runs[0]["t"] == "text":
        runs[0]["text"] = runs[0]["text"].lstrip(" ")
    if runs and runs[-1]["t"] == "text":
        runs[-1]["text"] = runs[-1]["text"].rstrip(" ")
    return [run for run in runs if run["t"] != "text" or run["text"]]


class _Builder:
    """A book's stored text as a print document."""

    def __init__(self, source: BookSource) -> None:
        self.source = source
        self.blocks: list[dict[str, Any]] = []
        self.notices = _Notices()
        self.open: dict[str, Any] | None = None   # the paragraph being filled, if any
        self.next_marker = DEFAULT_PARAGRAPH      # the paragraph the next content opens in
        self.verses = 0

    # -- blocks -----------------------------------------------------------

    def _close_block(self) -> None:
        if self.open is not None:
            if self.open["runs"]:
                self.blocks.append(self.open)
            self.open = None

    def _paragraph(self, marker: str, where: str) -> dict[str, Any]:
        base, level = split_marker(marker)
        if marker == _TABLE_ROW:
            self.notices.add("table", where)
            return {"kind": "para", "fn": "m", "runs": []}
        if base in _PLAIN_PARAGRAPHS:
            return {"kind": "para", "fn": base, "runs": []}
        if base in _LEVELLED_PARAGRAPHS:
            return {"kind": "para", "fn": base, "level": level, "runs": []}
        self.notices.add("paragraph", where, marker)
        return {"kind": "para", "fn": DEFAULT_PARAGRAPH, "runs": []}

    def _open_block(self, where: str) -> dict[str, Any]:
        if self.open is None:
            self.open = self._paragraph(self.next_marker or DEFAULT_PARAGRAPH, where)
        return self.open

    def _paragraph_mark(self, marker: str) -> None:
        """A paragraph marker was met: what is open ends, and the next content
        opens in `marker`. A break is drawn where it stands and changes
        nothing about the paragraph that follows it."""
        self._close_block()
        if marker in _BREAKS:
            self.blocks.append({"kind": "break", "fn": marker})
            return
        self.next_marker = marker

    # -- inline -----------------------------------------------------------

    def _runs(self, lift: LiftedVerse, start: int, end: int, *, first: bool) -> list[dict[str, Any]]:
        """plain[start:end] as runs of text, each with the style spans that
        cover it, and the notes that sit between them, in order."""
        plain = lift.plain
        notes = [
            note for note in lift.notes
            if start < note.position <= end or (first and note.position == start)
        ]
        cuts = {start, end}
        for span in lift.styles:
            for edge in (span.start, span.end):
                if start < edge < end:
                    cuts.add(edge)
        for note in notes:
            if start < note.position < end:
                cuts.add(note.position)
        edges = sorted(cuts)
        notes_at: dict[int, list[Any]] = {}
        for note in notes:
            notes_at.setdefault(note.position, []).append(note)

        runs: list[dict[str, Any]] = []
        if first:
            runs.extend(filter(None, (self._note(note) for note in notes_at.get(start, []))))
        for left, right in zip(edges, edges[1:]):
            text = _WHITESPACE.sub(" ", plain[left:right])
            if text:
                # Outermost first: the span that opened earliest.
                styles = tuple(
                    span.marker for span in lift.styles
                    if span.start <= left and span.end >= right and span.start < span.end
                    and span.marker in _INLINE_STYLES
                )
                runs.append(_text(text, styles))
            runs.extend(filter(None, (self._note(note) for note in notes_at.get(right, []))))
        return _trimmed(runs)

    def _note(self, note: Any) -> dict[str, Any] | None:
        allowed = _FOOTNOTE_PARTS if note.kind == "footnote" else _XREF_PARTS
        parts: list[dict[str, str]] = []
        for marker, text in note.parts:
            name = str(marker).lstrip("+").rstrip("*").lower()
            text = _WHITESPACE.sub(" ", str(text)).strip()
            if not text:
                continue
            # A reference is followed by a space in print: "3:8 the note".
            if name in {"fr", "xo"}:
                text += " "
            parts.append({"fn": name if name in allowed or name in _INLINE_STYLES else "", "text": text})
        if not parts:
            return None
        return {"t": "note", "kind": "f" if note.kind == "footnote" else "x", "parts": parts}

    def _fragment(self, raw: str, where: str) -> list[dict[str, Any]]:
        """A heading or a header line: one run of text, with its styles and notes."""
        lift = lift_verse(str(raw or ""))
        self._report(lift, str(raw or ""), where)
        return self._runs(lift, 0, len(lift.plain), first=True)

    def _report(self, lift: LiftedVerse, raw: str, where: str) -> None:
        for warning in lift.warnings:
            self.notices.add("markup", where, warning)
        for marker in dropped_content_markers(raw):
            self.notices.add(_DROPPED.get(marker, "alternate-number"), where)

    # -- the book ---------------------------------------------------------

    def _titles(self) -> tuple[list[tuple[int, str]], str]:
        titles: list[tuple[int, str]] = []
        names: dict[str, str] = {}
        for line in self.source.headers:
            tag = str(line.get("tag") or "").strip().lower()
            content = str(line.get("content") or "").strip()
            base, level = split_marker(tag)
            if base == "mt" and content:
                titles.append((level, content))
            elif tag in {"h", "toc1", "toc2", "toc3"} and content and tag not in names:
                names[tag] = content
        fallback = names.get("toc1") or names.get("h") or self.source.fallback_title or self.source.book_id
        if not titles:
            titles = [(1, fallback)]
        return titles, names.get("h") or names.get("toc2") or fallback

    def _introduction(self) -> None:
        for index, line in enumerate(self.source.headers):
            tag = str(line.get("tag") or "").strip().lower()
            content = str(line.get("content") or "")
            base, level = split_marker(tag)
            if base in _SILENT_HEADERS or base in {"mt", "h", "toc"}:
                continue
            where = f"introduction line {index + 1}"
            if base in _BREAKS:
                self.blocks.append({"kind": "break", "fn": base})
                continue
            if not content.strip():
                continue
            runs = self._fragment(content, where)
            if not runs:
                continue
            if base in _LEVELLED_HEADINGS:
                self.blocks.append({"kind": "heading", "fn": base, "level": level, "runs": runs})
            elif base in _PLAIN_HEADINGS:
                self.blocks.append({"kind": "heading", "fn": base, "runs": runs})
            elif base in _PLAIN_PARAGRAPHS:
                self.blocks.append({"kind": "para", "fn": base, "runs": runs})
            elif base in _LEVELLED_PARAGRAPHS:
                self.blocks.append({"kind": "para", "fn": base, "level": level, "runs": runs})
            else:
                self.notices.add("paragraph", where, tag)
                self.blocks.append({"kind": "para", "fn": "ip", "runs": runs})

    def _heading(self, heading: dict[str, str], where: str) -> None:
        tag = str(heading.get("tag") or "s").strip().lower()
        runs = self._fragment(str(heading.get("text") or ""), where)
        if not runs:
            return
        base, level = split_marker(tag)
        self._close_block()
        if base in _LEVELLED_HEADINGS:
            self.blocks.append({"kind": "heading", "fn": base, "level": level, "runs": runs})
        elif base in _PLAIN_HEADINGS:
            self.blocks.append({"kind": "heading", "fn": base, "runs": runs})
        else:
            self.notices.add("heading", where, tag)
            self.blocks.append({"kind": "heading", "fn": "s", "level": 1, "runs": runs})

    def _verse(self, chapter: str, key: str, raw: str, *, first_numbered: bool) -> None:
        where = f"{chapter}:{key}"
        lift = lift_verse(raw)
        self._report(lift, raw, where)
        marks = sorted(lift.paras, key=lambda mark: mark.position)
        number: dict[str, Any] | None = None
        if key != FRONT_KEY:
            number = {"t": "verse", "number": key}
            if first_numbered:
                number["first"] = True

        def place(runs: list[dict[str, Any]]) -> None:
            nonlocal number
            block = self._open_block(where)
            if block["runs"]:
                # Only a verse's first run can land in a paragraph that already
                # has text (a mark inside a verse closes the paragraph), so
                # this is the space between two verses. It is text, not a
                # markup space: Typst drops a markup space that follows a note
                # (seen on Philippians 1:1-2, where verse 2's number ran into
                # verse 1).
                block["runs"].append(_text(" "))
            if number is not None:
                block["runs"].append(number)
                number = None
            block["runs"].extend(runs)

        start = 0
        for index in range(len(marks) + 1):
            end = marks[index].position if index < len(marks) else len(lift.plain)
            runs = self._runs(lift, start, end, first=index == 0)
            if runs:
                place(runs)
            if index < len(marks):
                self._paragraph_mark(marks[index].marker)
            start = end
        if number is not None:
            # A verse with no text still has its number: an empty verse is a
            # fact about the book, and the reader shows it too.
            place([])

    def _chapter(self, chapter: ChapterSource) -> None:
        self._close_block()
        number = str(chapter.number)
        self.blocks.append({"kind": "chapter", "number": number, "display": number})
        self.next_marker = DEFAULT_PARAGRAPH
        first_numbered = True
        for key, raw in chapter.verses:
            key = str(key)
            for heading in chapter.headings.get(key) or []:
                self._heading(heading, f"{number}:{key}")
            opener = chapter.openers.get(key)
            if opener is not None:
                # Only the preserved source knows this one: the chapter's first
                # verse, or a verse a heading introduces.
                self._close_block()
                self.next_marker = str(opener) or DEFAULT_PARAGRAPH
            self._verse(number, key, str(raw or ""), first_numbered=first_numbered and key != FRONT_KEY)
            if key != FRONT_KEY:
                first_numbered = False
            self.verses += 1
        self._close_block()

    def build(self) -> dict[str, Any]:
        titles, running = self._titles()
        title_runs = [{"level": level, "runs": self._fragment(text, "title")} for level, text in titles]
        running_runs = self._fragment(running, "running head")
        self._introduction()
        for chapter in self.source.chapters:
            self._chapter(chapter)
        return {
            "bookId": self.source.book_id,
            "titles": title_runs,
            "running": running_runs,
            "blocks": self.blocks,
            "notices": self.notices.listed(),
        }


def build_document(source: BookSource) -> dict[str, Any]:
    """The print document of a book as the project stores it."""
    return _Builder(source).build()


# -- Typst ----------------------------------------------------------------


def _emit_text(run: dict[str, Any], mark: str = "") -> str:
    # The places a long word may be broken are put in here, as the Typst is
    # written, and nowhere else: the print document never holds them.
    markup = text_run(with_breaks(run["text"], mark) if mark else run["text"])
    for style in reversed(run.get("styles") or ()):
        markup = f"#{style}[{markup}]"
    return markup


def _emit_note(run: dict[str, Any], mark: str = "") -> str:
    parts = []
    for part in run["parts"]:
        markup = text_run(with_breaks(part["text"], mark) if mark else part["text"])
        parts.append(f"#{part['fn']}[{markup}]" if part["fn"] else markup)
    return f"#{run['kind']}[{' '.join(parts)}]"


def _emit_runs(runs: list[dict[str, Any]], mark: str = "") -> str:
    out: list[str] = []
    for run in runs:
        if run["t"] == "text":
            out.append(_emit_text(run, mark))
        elif run["t"] == "verse":
            first = ", first: true" if run.get("first") else ""
            out.append(f"#v({text_literal(run['number'])}{first})")
        else:
            out.append(_emit_note(run, mark))
    return "".join(out)


# Paragraphs set centred or to the right: a word broken at a line's end reads
# badly there, as it does in a heading.
_UNBROKEN_PARAGRAPHS = frozenset({"pc", "qc", "qr", "pr", "pmr", "d", "lit", "cls"})


def _emit_block(block: dict[str, Any], book_id: str, order: int, mark: str = "") -> str:
    kind = block["kind"]
    if kind == "chapter":
        return (
            f"#chapter(book: {text_literal(book_id)}, number: {text_literal(block['number'])}, "
            f"display: {text_literal(block['display'])}, order: {order})\n"
        )
    if kind == "break":
        return f"#{block['fn']}\n"
    # A heading is a line or two of large type: a word broken in it reads badly.
    name = block["fn"]
    if kind == "heading" or name in _UNBROKEN_PARAGRAPHS:
        mark = ""
    body = _emit_runs(block["runs"], mark)
    if kind == "heading":
        call = (f"#{_LEVELLED_HEADINGS[name]}({block['level']})[{body}]" if name in _LEVELLED_HEADINGS
                else f"#{name}[{body}]")
    elif name in _LEVELLED_PARAGRAPHS:
        call = f"#{name}({block['level']}em)[{body}]"
    else:
        call = f"#{name}[{body}]"
    return call + "\n"


def emit_document(document: dict[str, Any], *, breaks: str = "") -> EmittedBook:
    """The Typst document for a print document `build_document` made.

    `breaks` is the character to put where a long word in an Indic script may
    be broken at a line's end (`indic_syllables.SOFT_HYPHEN` draws a hyphen
    there, `ZERO_WIDTH_SPACE` draws nothing), or "" for none. It goes into
    paragraphs and notes, not into headings, titles or centred paragraphs."""
    blocks = document["blocks"]
    first_chapter = next((index for index, block in enumerate(blocks) if block["kind"] == "chapter"), len(blocks))
    introduction = first_chapter > 0
    out = [
        "// Written by Bridge for a print preview (#532). Derived, not a project file.\n"
        '#import "templates/default_marker_styles.typ": *\n'
        '#import "templates/bridge_layout.typ": *\n'
        "#show: layout\n",
        "#set page(columns: 1)\n" if introduction else "#set page(columns: bridge_columns)\n",
    ]
    titles = "".join(f"({title['level']}, [{_emit_runs(title['runs'])}]), " for title in document["titles"])
    out.append(f"#book_start(titles: ({titles}), running: [{_emit_runs(document['running'])}])\n")
    order = 0
    verses = 0
    for index, block in enumerate(blocks):
        if index == first_chapter and introduction:
            out.append("#pagebreak(weak: true)\n#set page(columns: bridge_columns)\n")
        if block["kind"] == "chapter":
            order += 1
        else:
            verses += sum(1 for run in block.get("runs") or () if run["t"] == "verse")
        out.append(_emit_block(block, document["bookId"], order, breaks))
    return EmittedBook(
        source="".join(out),
        notices=tuple(dict(notice) for notice in document.get("notices") or ()),
        chapters=order,
        verses=verses,
        has_introduction=introduction,
    )


def emit_book(source: BookSource, *, breaks: str = "") -> EmittedBook:
    """The Typst document for `source`, and what it could not show. `breaks`
    is `emit_document`'s."""
    builder = _Builder(source)
    emitted = emit_document(builder.build(), breaks=breaks)
    # A verse stored before verse 1 has no number run; the count is the book's.
    return EmittedBook(emitted.source, emitted.notices, emitted.chapters, builder.verses, emitted.has_introduction)
