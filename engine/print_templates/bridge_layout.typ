// Bridge print preview layout (#532).
//
// Derived from Bible Glyph's templates/single_column.typ and two_column.typ
// (see NOTICE.md). What Bridge changed: one layout for both column counts,
// no book-list page, and one switch per option of the Print preview dialog.
// The marker styles themselves are Glyph's, in default_marker_styles.typ,
// imported by the generated document before this file; the definitions below
// replace the few that an option has to control.
//
// Every option arrives through `sys.inputs` as a string, so the generated
// document is the same whatever the reviewer chose and only the compile
// differs. Nothing here reads a file outside the run folder.

#import "default_marker_styles.typ": noteFn, crossrefFn

#let _opt(name, default) = sys.inputs.at(name, default: default)
#let _on(name, default) = _opt(name, if default { "1" } else { "0" }) == "1"

#let bridge_columns = if _opt("columns", "1") == "2" { 2 } else { 1 }
#let bridge_paper = if _opt("paper", "a4") == "us-letter" { "us-letter" } else { "a4" }
#let bridge_page_numbers = _on("page_numbers", true)
#let bridge_verse_numbers = _on("verse_numbers", true)
#let bridge_footnotes = _on("footnotes", true)
#let bridge_crossrefs = _on("crossrefs", true)
#let bridge_drop_caps = _on("drop_caps", true)
#let bridge_hyphenate = _on("hyphenate", false)
#let bridge_tracking = _on("tracking", false)
#let bridge_lang = _opt("lang", "en")
// The body text's size in points. Everything else is set relative to it.
#let bridge_text_size = float(_opt("text_size", "9")) * 1pt
// Font families in order, "|" between them: the chosen one, then the bundled
// face for the language, then Typst's own.
#let bridge_fonts = _opt("fonts", "").split("|").filter(name => name != "")

#let maintitle = state("maintitle", [])
#let running_head = state("running_head", [])
#let current_chapter = state("bridge-current-chapter", "")

#let renderNoteEntry(entry) = {
  set text(size: 0.85em)
  let label = (entry.note.numbering)(1)
  if label != [] {
    [#text(fill: maroon)[#label]#h(0.25em)#entry.note.body#h(0.8em)]
  } else {
    [#entry.note.body#h(0.8em)]
  }
}

// The running head: book name and the chapters on the page on the outer
// side, the page number (when asked for) on the other.
#let _page_header() = context {
  let pagenum = here().page()
  let all-chaps = query(selector(<chapter>))
  let prev-chaps = all-chaps.filter(chap => chap.location().page() < pagenum)
  let prev-chap = if prev-chaps.len() > 0 { prev-chaps.last().value } else { none }
  let page-chap-items = all-chaps.filter(chap => chap.location().page() == pagenum)
  let page-chaps = page-chap-items.map(chap => chap.value)
  let chaps = ()
  if (
    page-chap-items.len() > 0
    and prev-chap != none
    and page-chap-items.first().location().position().y > 110pt
  ) {
    chaps.push(prev-chap.display)
  }
  for chap in page-chaps {
    if not chap.display in chaps {
      chaps.push(chap.display)
    }
  }
  let chapter-text = if chaps.len() == 0 {
    if prev-chap != none { prev-chap.display } else { none }
  } else if chaps.len() == 1 {
    chaps.first()
  } else {
    chaps.first() + "–" + chaps.last()
  }
  let book = [#running_head.get()#if chapter-text != none [ #sym.space.en #chapter-text ]]
  let number = if bridge_page_numbers { counter(page).display() } else { [] }
  if calc.odd(pagenum) {
    [#book #h(1fr) #number]
  } else {
    [#number #h(1fr) #book]
  }
  counter("bg-fn").update(0)
}

#let layout(doc) = {
  set text(size: bridge_text_size, lang: bridge_lang, hyphenate: bridge_hyphenate)
  set text(font: bridge_fonts) if bridge_fonts.len() > 0
  state("bg-note-mode", "native").update("native-xref-footnote")
  set footnote(numbering: "a")
  set footnote.entry(
    separator: line(length: 100%, stroke: 0.4pt),
    clearance: 0.8em,
    gap: 0.35em,
    indent: 0pt,
  )
  show footnote: set text(fill: maroon, size: 0.65em)
  show footnote.entry: entry => renderNoteEntry(entry)
  set page(
    paper: bridge_paper,
    numbering: "1",
    header: _page_header(),
    footer: none,
    columns: 1,
  )
  set par(first-line-indent: 1em, justify: true, leading: 0.5em)
  // Letter spacing as a second means of filling a justified line, so the
  // gaps between words need not carry all of it. Small on purpose: the
  // amounts Typst's own documentation suggests are 0.01 to 0.02em.
  set par(justification-limits: (tracking: (min: -0.01em, max: 0.03em))) if bridge_tracking
  doc
}

// The book's title block. `titles` is an array of (level, content), the \mt
// lines in order; `running` is the name for the running head.
#let book_start(titles: (), running: []) = {
  maintitle.update(titles.map(title => title.at(1)).join(linebreak()))
  running_head.update(running)
  place(top + center, float: true, scope: "parent", clearance: 2em)[
    #for title in titles {
      heading(level: calc.min(title.at(0), 3), outlined: false)[#title.at(1)]
    }
  ]
}

// A chapter starts here. With drop caps the number is drawn by the first
// verse (`v` below); without them it is a heading line of its own.
#let chapter(book: "", number: "", display: "", order: 0) = {
  [#metadata((book: book, chapter: number, display: display, order: order)) <chapter>]
  current_chapter.update(display)
  if not bridge_drop_caps {
    block(sticky: true, above: 1.4em, below: 0.7em, width: 100%)[
      #align(center, text(fill: maroon, weight: "bold", size: 1.5em)[#display])
    ]
  }
}

// A verse number. `first` marks the first verse of its chapter, which
// carries the chapter number when drop caps are on.
//
// Nothing here may leave a place where a line can break: a number must stay
// with the word after it, so the gap after a chapter number is a no-break
// space and a verse number has none. `typographic: false` because a script
// font may carry superscript glyphs for a few digits only (Noto Serif Tamil
// has 2, 3 and 4, for Grantha letters), which made verses 2, 3, 4, 32, 33 ...
// heavier than the rest (seen on Luke 1, 2026-12-03).
#let v(num, first: false) = {
  if first and bridge_drop_caps {
    context text(fill: maroon, weight: "bold", size: 2em)[#current_chapter.get()]
    sym.space.nobreak.narrow
  } else if bridge_verse_numbers {
    super(typographic: false, text(fill: maroon)[#num])
  }
}

// Notes follow the dialog's switches. Off means no caller and no note.
#let f(term) = { if bridge_footnotes { noteFn(term) } }
#let fe(term) = { if bridge_footnotes { noteFn(term) } }
#let ef(term) = { if bridge_footnotes { noteFn(term) } }
#let x(term) = { if bridge_crossrefs { crossrefFn(term) } }
#let ex(term) = { if bridge_crossrefs { crossrefFn(term) } }

// An introduction's section heading (\is). Glyph names this function `is`,
// which Typst has announced as a future keyword, so the generated document
// calls this name instead.
#let isec(num, term) = {
  align(center, heading(level: calc.min(num + 2, 6), outlined: false)[#text(size: 1em)[#term]])
}

// \no: back to ordinary text inside a styled run. Glyph's version drops its
// content, which would lose words.
#let no(term) = {
  text(style: "normal", weight: "regular", fill: black, tracking: 0pt)[#term]
}
