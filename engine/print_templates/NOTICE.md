# Print preview page styles

The Typst files the print preview (#532) compiles a book against. Bridge-owned
code in the sense `engine/proofreading_toolkit/` is: not a vendor tree, and
changed here when Bridge needs it changed. Decided by Joel for the team on
2026-12-03 (`docs/DECISIONS.md`), for the maintainer to look at.

## Where they came from

Bible Glyph (`typst-for-usfm`, version 1.0.0-beta.5 in its `pyproject.toml`),
BCS's own USFM to PDF service, as Joel shared its source on 2026-12-03. Its
tree carries no licence file; Joel's word on that day is that it is BCS open
source. Nothing of its Python was taken: no converter, no web service, no
second USFM parser. Bridge writes the Typst document itself
(`tc_ai_bridge/print_typst.py`) from text its own reader has already lifted.

| File | Origin | Changed? |
|---|---|---|
| `default_marker_styles.typ` | Glyph's `templates/default_marker_styles.typ` | No. Byte for byte; sha256 `1edf2ac85ab0c71eadf56edd5432264afcf7214889ecc6ebc83c43beef88ea2c`. |
| `bridge_layout.typ` | Written for Bridge, from Glyph's `templates/single_column.typ` and `two_column.typ` | Yes, see below. |

## What `bridge_layout.typ` does differently from Glyph's two layouts

- One file for one and two columns, and no "Books" list page: a preview is of
  one book.
- A switch for each option of the Print preview dialog, read from `sys.inputs`
  so the generated document is the same whatever was chosen: columns, page
  size, page numbers, verse numbers, footnotes, cross-references, drop-cap
  chapter numbers, hyphenation, letter spacing, language, font list, text size.
- It replaces six of Glyph's definitions, which the generated document imports
  after `default_marker_styles.typ` so the later one wins:
  - `v`: takes the verse as a string and a `first` flag instead of testing for
    the text "1", so a bridged first verse (`1-2`) still carries the chapter
    number; draws nothing where a line could break between a number and its
    word; and sets `typographic: false`, because Noto Serif Tamil carries
    superscript glyphs for 2, 3 and 4 only and those verses came out heavier.
  - `f`, `fe`, `ef`, `x`, `ex`: follow the footnote and cross-reference
    switches.
  - `no`: Glyph's drops its content, which would lose words.
- It adds `chapter`, `book_start` and `isec`. `isec` is Glyph's `is` under
  another name: Typst 0.15 warns that `is` will become a keyword.

## What is known about these styles and not fixed

- **The layout does not always settle.** Glyph gathers a page's
  cross-references into one note with a page-wide query; on Luke Typst gives
  up after five passes ("document did not converge"). The pages are still
  made. The preview says so in its notes, because a note or a running head may
  then sit on a neighbouring page. Seen 2026-12-03 on the Tamil IRV Luke.
- `default_marker_styles.typ` still defines `is`, so every compile carries
  that one warning. The service does not show it.
- A chapter number with drop caps on is the large number at the start of the
  first verse's line, as in Glyph. It is not a two-line drop cap with the text
  wrapped beside it; Typst has no such thing built in.
- Hyphenation is Typst's own for the languages its compiler carries patterns
  for. Glyph hyphenates Indic scripts with the `hy-dro-gen` Typst package and
  pattern files, which Typst downloads; that is not bundled here. Since
  2026-12-04 Bridge marks the break places for thirteen Indic languages
  itself, between syllables (`tc_ai_bridge/indic_syllables.py`), and writes
  them into the text it hands these styles; the styles know nothing of it.
  The rule has not been checked by a reader of any of those languages.
- Letter spacing (`tracking` in `sys.inputs`) lets a justified line stretch
  between letters by -0.01em to 0.03em. The numbers are a first guess from
  Typst's documentation, not a measured choice.

## Typst version

Written for and run with Typst 0.15.1 (the `typst` Python package 0.15.2,
pinned in `engine/pyproject.toml`). Typst is pre-1.0 and its language can
change between 0.x releases: check these files against a new version before
moving the pin.
