"""Typst source for a print preview of one book (#532).

Bridge's own emitter: the stored text of a book in, a Typst document out, for
the styles in `engine/print_templates/`. It takes nothing from Bible Glyph's
Python (that converter reads USFM with a second parser and writes verse text
straight into Typst markup); it speaks the same function vocabulary as Glyph's
style file (`#p[..]`, `#q(1em)[..]`, `#s(1)[..]`, `#f[..]`, `#wj[..]`), so that
file works unchanged.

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

from .usfm_verse import LiftedVerse, dropped_content_markers, lift_verse

# Paragraph markers Glyph's styles define as `#name[content]`.
_PLAIN_PARAGRAPHS = frozenset({
    "p", "m", "po", "cls", "pr", "pc", "pm", "pmo", "pmc", "pmr", "lit", "nb",
    "qr", "qc", "qa", "qd", "lh", "lf", "d",
    "ip", "ipi", "im", "imi", "ipq", "imq", "ipr", "ipc", "iex", "ie", "iot",
})
# ... and as `#name(<level>em)[content]`.
_LEVELLED_PARAGRAPHS = frozenset({"pi", "q", "qm", "mi", "ph", "li", "lim", "iq", "ili", "io"})
# Headings: `#name(<level>)[content]`, and the ones with no level.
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

# The space between two verses of one paragraph, as text.
_VERSE_GAP = '#" ";'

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


@dataclass(frozen=True)
class _Piece:
    """A run of text with its styles, or one note already written as Typst."""
    text: str = ""
    styles: tuple[str, ...] = ()
    note: str = ""


class _Notices:
    def __init__(self) -> None:
        self._found: dict[str, dict[str, Any]] = {}

    def add(self, code: str, where: str, detail: str = "") -> None:
        entry = self._found.get(code)
        if entry is None:
            entry = {"code": code, "message": _NOTICE_TEXT[code], "count": 0, "first": where, "detail": detail}
            self._found[code] = entry
        entry["count"] += 1

    def listed(self) -> tuple[dict[str, Any], ...]:
        return tuple(sorted(self._found.values(), key=lambda item: (-item["count"], item["code"])))


class _Emitter:
    def __init__(self, source: BookSource) -> None:
        self.source = source
        self.out: list[str] = []
        self.notices = _Notices()
        self.open_marker: str | None = None    # the paragraph being written, if any
        self.block_has_text = False
        self.next_marker = DEFAULT_PARAGRAPH   # the paragraph the next content opens in
        self.verses = 0

    # -- blocks -----------------------------------------------------------

    def _close_block(self) -> None:
        if self.open_marker is not None:
            self.out.append("]\n")
            self.open_marker = None
            self.block_has_text = False

    def _open_block(self, where: str) -> None:
        if self.open_marker is not None:
            return
        marker = self.next_marker or DEFAULT_PARAGRAPH
        base, level = split_marker(marker)
        if marker == _TABLE_ROW:
            self.notices.add("table", where)
            call = "#m["
        elif base in _PLAIN_PARAGRAPHS:
            call = f"#{base}["
        elif base in _LEVELLED_PARAGRAPHS:
            call = f"#{base}({level}em)["
        else:
            self.notices.add("paragraph", where, marker)
            call = "#p["
        self.out.append(call)
        self.open_marker = marker
        self.block_has_text = False

    def _paragraph_mark(self, marker: str) -> None:
        """A paragraph marker was met: what is open ends, and the next content
        opens in `marker`. A break is drawn where it stands and changes
        nothing about the paragraph that follows it."""
        self._close_block()
        if marker in _BREAKS:
            self.out.append(f"#{marker}\n")
            return
        self.next_marker = marker

    # -- inline -----------------------------------------------------------

    def _pieces(self, lift: LiftedVerse, start: int, end: int, *, first: bool) -> list[_Piece]:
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

        pieces: list[_Piece] = []
        if first:
            pieces.extend(_Piece(note=self._note(note)) for note in notes_at.get(start, []))
        for left, right in zip(edges, edges[1:]):
            text = _WHITESPACE.sub(" ", plain[left:right])
            if text:
                # Outermost first: the span that opened earliest.
                styles = tuple(
                    span.marker for span in lift.styles
                    if span.start <= left and span.end >= right and span.start < span.end
                    and span.marker in _INLINE_STYLES
                )
                pieces.append(_Piece(text=text, styles=styles))
            pieces.extend(_Piece(note=self._note(note)) for note in notes_at.get(right, []))
        return [piece for piece in pieces if piece.text or piece.note]

    def _join(self, pieces: list[_Piece]) -> str:
        """The pieces as Typst, with the whitespace at the two ends of the run
        dropped. Trimming happens here, after splitting, so the space between
        a styled word and the next word is never lost."""
        parts: list[str] = []
        last = len(pieces) - 1
        for index, piece in enumerate(pieces):
            if piece.note:
                parts.append(piece.note)
                continue
            text = piece.text
            if index == 0:
                text = text.lstrip(" ")
            if index == last:
                text = text.rstrip(" ")
            if not text:
                continue
            run = text_run(text)
            for style in reversed(piece.styles):
                run = f"#{style}[{run}]"
            parts.append(run)
        return "".join(parts)

    def _note(self, note: Any) -> str:
        allowed = _FOOTNOTE_PARTS if note.kind == "footnote" else _XREF_PARTS
        parts: list[str] = []
        for marker, text in note.parts:
            name = str(marker).lstrip("+").rstrip("*").lower()
            text = _WHITESPACE.sub(" ", str(text)).strip()
            if not text:
                continue
            # A reference is followed by a space in print: "3:8 the note".
            run = text_run(text + " ") if name in {"fr", "xo"} else text_run(text)
            if name in allowed or name in _INLINE_STYLES:
                parts.append(f"#{name}[{run}]")
            else:
                parts.append(run)
        if not parts:
            return ""
        call = "f" if note.kind == "footnote" else "x"
        return f"#{call}[{' '.join(parts)}]"

    def _fragment(self, raw: str, where: str) -> str:
        """A heading or a header line: one run, with its styles and notes."""
        lift = lift_verse(str(raw or ""))
        self._report(lift, str(raw or ""), where)
        return self._join(self._pieces(lift, 0, len(lift.plain), first=True))

    def _report(self, lift: LiftedVerse, raw: str, where: str) -> None:
        for warning in lift.warnings:
            self.notices.add("markup", where, warning)
        for marker in dropped_content_markers(raw):
            self.notices.add(_DROPPED.get(marker, "alternate-number"), where)

    # -- the book ---------------------------------------------------------

    def _titles(self) -> tuple[list[tuple[int, str]], str, bool]:
        titles: list[tuple[int, str]] = []
        names: dict[str, str] = {}
        introduction = False
        for line in self.source.headers:
            tag = str(line.get("tag") or "").strip().lower()
            content = str(line.get("content") or "").strip()
            base, level = split_marker(tag)
            if base == "mt" and content:
                titles.append((level, content))
            elif tag in {"h", "toc1", "toc2", "toc3"} and content and tag not in names:
                names[tag] = content
            elif base not in _SILENT_HEADERS and base not in {"mt", "h", "toc"} and (content or base in _BREAKS):
                introduction = True
        fallback = names.get("toc1") or names.get("h") or self.source.fallback_title or self.source.book_id
        if not titles:
            titles = [(1, fallback)]
        running = names.get("h") or names.get("toc2") or fallback
        return titles, running, introduction

    def _introduction(self) -> None:
        for index, line in enumerate(self.source.headers):
            tag = str(line.get("tag") or "").strip().lower()
            content = str(line.get("content") or "")
            base, level = split_marker(tag)
            if base in _SILENT_HEADERS or base in {"mt", "h", "toc"}:
                continue
            where = f"introduction line {index + 1}"
            if base in _BREAKS:
                self.out.append(f"#{base}\n")
                continue
            if not content.strip():
                continue
            body = self._fragment(content, where)
            if not body:
                continue
            if base in _LEVELLED_HEADINGS:
                self.out.append(f"#{_LEVELLED_HEADINGS[base]}({level})[{body}]\n")
            elif base in _PLAIN_HEADINGS or base in _PLAIN_PARAGRAPHS:
                self.out.append(f"#{base}[{body}]\n")
            elif base in _LEVELLED_PARAGRAPHS:
                self.out.append(f"#{base}({level}em)[{body}]\n")
            else:
                self.notices.add("paragraph", where, tag)
                self.out.append(f"#ip[{body}]\n")

    def _heading(self, heading: dict[str, str], where: str) -> None:
        tag = str(heading.get("tag") or "s").strip().lower()
        body = self._fragment(str(heading.get("text") or ""), where)
        if not body:
            return
        base, level = split_marker(tag)
        self._close_block()
        if base in _LEVELLED_HEADINGS:
            self.out.append(f"#{_LEVELLED_HEADINGS[base]}({level})[{body}]\n")
        elif base in _PLAIN_HEADINGS:
            self.out.append(f"#{base}[{body}]\n")
        else:
            self.notices.add("heading", where, tag)
            self.out.append(f"#s(1)[{body}]\n")

    def _verse(self, chapter: str, key: str, raw: str, *, first_numbered: bool) -> None:
        where = f"{chapter}:{key}"
        lift = lift_verse(raw)
        self._report(lift, raw, where)
        marks = sorted(lift.paras, key=lambda mark: mark.position)
        number = "" if key == FRONT_KEY else (
            f"#v({text_literal(key)}, first: true)" if first_numbered else f"#v({text_literal(key)})"
        )
        start = 0
        for index in range(len(marks) + 1):
            end = marks[index].position if index < len(marks) else len(lift.plain)
            body = self._join(self._pieces(lift, start, end, first=index == 0))
            if body:
                if self.open_marker is None:
                    self._open_block(where)
                elif self.block_has_text:
                    # Only a verse's first run can land in a paragraph that
                    # already has text (a mark inside a verse closes the
                    # paragraph), so this is the space between two verses. It is
                    # written as text, not as a markup space: Typst drops a
                    # markup space that follows a note (seen on Philippians
                    # 1:1-2, where verse 2's number ran into verse 1).
                    self.out.append(_VERSE_GAP)
                if number:
                    self.out.append(number)
                    number = ""
                self.out.append(body)
                self.block_has_text = True
            if index < len(marks):
                self._paragraph_mark(marks[index].marker)
            start = end
        if number:
            # A verse with no text still has its number: an empty verse is a
            # fact about the book, and the reader shows it too.
            if self.open_marker is None:
                self._open_block(where)
            elif self.block_has_text:
                self.out.append(_VERSE_GAP)
            self.out.append(number)
            self.block_has_text = True

    def _chapter(self, chapter: ChapterSource, order: int) -> None:
        self._close_block()
        number = str(chapter.number)
        self.out.append(
            f"#chapter(book: {text_literal(self.source.book_id)}, number: {text_literal(number)}, "
            f"display: {text_literal(number)}, order: {order})\n"
        )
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

    def emit(self) -> EmittedBook:
        titles, running, introduction = self._titles()
        self.out.append(
            "// Written by Bridge for a print preview (#532). Derived, not a project file.\n"
            '#import "templates/default_marker_styles.typ": *\n'
            '#import "templates/bridge_layout.typ": *\n'
            "#show: layout\n"
        )
        self.out.append("#set page(columns: 1)\n" if introduction else "#set page(columns: bridge_columns)\n")
        title_items = "".join(
            f"({level}, [{self._fragment(text, 'title')}]), " for level, text in titles
        )
        self.out.append(
            f"#book_start(titles: ({title_items}), running: [{self._fragment(running, 'running head')}])\n"
        )
        if introduction:
            self._introduction()
            self.out.append("#pagebreak(weak: true)\n#set page(columns: bridge_columns)\n")
        for order, chapter in enumerate(self.source.chapters, start=1):
            self._chapter(chapter, order)
        return EmittedBook(
            source="".join(self.out),
            notices=self.notices.listed(),
            chapters=len(self.source.chapters),
            verses=self.verses,
            has_introduction=introduction,
        )


def emit_book(source: BookSource) -> EmittedBook:
    """The Typst document for `source`, and what it could not show."""
    return _Emitter(source).emit()
