"""The print preview's emitter (#532): stored text in, Typst out. No compile
here; `test_print_compile.py` runs the result through Typst."""
from __future__ import annotations

import re

from tc_ai_bridge.print_typst import (
    BookSource, ChapterSource, emit_book, split_marker, text_literal, text_run,
)
from tc_ai_bridge.usfm_verse import dropped_content_markers
from tests.support.print_preview import TORTURE, book_source_from_usfm

_STRING = re.compile(r'"(?:[^"\\]|\\.)*"')


def _book(verses, *, headings=None, openers=None, headers=(), number="1", book_id="PSA", fallback=""):
    chapter = ChapterSource(number=number, verses=tuple(verses), headings=headings or {}, openers=openers or {})
    return BookSource(book_id=book_id, headers=tuple(headers), chapters=(chapter,), fallback_title=fallback)


def _body(source: str) -> str:
    """The document after its title block: the chapters."""
    return source.split("#chapter(", 1)[1].split("\n", 1)[1]


def _unquote(literal: str) -> str:
    return re.sub(r"\\(.)", r"\1", literal[1:-1])


def test_a_string_literal_escapes_only_what_a_string_reads():
    assert text_literal('say "hi" \\ there') == '"say \\"hi\\" \\\\ there"'
    assert text_run("$5 #1") == '#"$5 #1";'
    # A control character has no place in print and cannot sit in a literal.
    assert text_literal("a\x00b\x1fc") == '"abc"'


def test_marker_levels_are_read_off_the_name():
    assert split_marker("q2") == ("q", 2)
    assert split_marker("s") == ("s", 1)
    assert split_marker("IMT1") == ("imt", 1)


def test_verse_text_never_reaches_typst_markup():
    book = emit_book(_book([("1", TORTURE)], openers={"1": "p"}))
    body = _body(book.source)
    # Every character of the verse is inside a string literal ...
    assert TORTURE in [_unquote(match) for match in _STRING.findall(body)]
    # ... and what is left outside the literals is only call syntax.
    structure = _STRING.sub('""', body)
    assert re.fullmatch(r'[a-z0-9_#()\[\]",:; \n]*', structure), structure


def test_a_verse_opens_in_the_paragraph_the_one_before_it_last_started():
    book = emit_book(_book(
        [("1", "line one\n\\q2 line two\n\\q1"), ("2", "line three")], openers={"1": "q1"},
    ))
    assert _body(book.source) == (
        '#q(1em)[#v("1", first: true)#"line one";]\n'
        '#q(2em)[#"line two";]\n'
        '#q(1em)[#v("2")#"line three";]\n'
    )


def test_verses_with_no_mark_between_them_share_a_paragraph():
    book = emit_book(_book([("1", "First."), ("2", "Second."), ("3", "Third.")], openers={"1": "p"}))
    assert _body(book.source) == (
        '#p[#v("1", first: true)#"First.";#" ";#v("2")#"Second.";#" ";#v("3")#"Third.";]\n'
    )


def test_a_heading_ends_the_paragraph_and_a_psalm_title_keeps_its_own_style():
    book = emit_book(_book(
        [("1", "One."), ("2", "Two.")],
        headings={"1": [{"tag": "d", "text": "A psalm of David."}], "2": [{"tag": "s2", "text": "Next"}]},
        openers={"1": "q1", "2": "p"},
    ))
    assert _body(book.source) == (
        '#d[#"A psalm of David.";]\n'
        '#q(1em)[#v("1", first: true)#"One.";]\n'
        '#s(2)[#"Next";]\n'
        '#p[#v("2")#"Two.";]\n'
    )


def test_a_stanza_break_is_drawn_and_the_poetry_goes_on_after_it():
    book = emit_book(_book([("1", "one\n\\b\n\\q1"), ("2", "two")], openers={"1": "q1"}))
    assert _body(book.source) == (
        '#q(1em)[#v("1", first: true)#"one";]\n#b\n#q(1em)[#v("2")#"two";]\n'
    )


def test_notes_keep_their_parts_and_character_styles_nest():
    verse = (
        "Blessed\\f + \\fr 1:1 \\ft Or \\fq happy\\f* is the \\wj man of the \\+nd Lord\\+nd*\\wj*."
        "\\x - \\xo 1:1 \\xt Jos 1:8\\x*"
    )
    body = _body(emit_book(_book([("1", verse)], openers={"1": "p"})).source)
    assert '#f[#fr[#"1:1 ";] #ft[#"Or";] #fq[#"happy";]]' in body
    assert '#x[#xo[#"1:1 ";] #xt[#"Jos 1:8";]]' in body
    assert '#wj[#"man of the ";]#wj[#nd[#"Lord";]]' in body


def test_verse_keys_are_text_and_text_before_verse_one_has_no_number():
    book = emit_book(_book(
        [("front", "A line before the first verse."), ("1-2", "Bridged."), ("3a", "Lettered.")],
        openers={"front": "p"},
    ))
    body = _body(book.source)
    assert body.startswith('#p[#"A line before the first verse.";#" ";#v("1-2", first: true)#"Bridged.";')
    assert '#v("3a")#"Lettered.";' in body
    assert book.verses == 3


def test_an_empty_verse_still_shows_its_number():
    body = _body(emit_book(_book([("1", "One."), ("2", "")], openers={"1": "p"})).source)
    assert body == '#p[#v("1", first: true)#"One.";#" ";#v("2")]\n'


def test_what_cannot_be_drawn_is_counted_and_located():
    book = emit_book(_book(
        [
            ("1", "Rows:\n\\tr \\th1 Day \\th2 Tribe\n\\tr \\tc1 1st \\tc2 Judah\n\\p"),
            ("2", 'See \\fig A boat|src="boat.png" size="col"\\fig* here \\va 3\\va*.'),
            ("3", "An unclosed \\wj style."),
        ],
        openers={"1": "p"},
    ))
    notices = {notice["code"]: notice for notice in book.notices}
    assert notices["table"]["count"] == 2 and notices["table"]["first"] == "1:1"
    assert notices["fig"]["count"] == 1 and notices["fig"]["first"] == "1:2"
    assert notices["alternate-number"]["count"] == 1
    assert notices["markup"]["first"] == "1:3" and notices["markup"]["detail"]
    # A table row is still printed, as a line of its own.
    assert '#m[#"Day Tribe";]' in book.source
    # The picture's caption and file name are not printed as verse text.
    assert "boat" not in book.source


def test_a_paragraph_marker_with_no_style_is_set_as_a_paragraph_and_said():
    book = emit_book(_book([("1", "Text.")], openers={"1": "zzz"}))
    assert '#p[#v("1", first: true)#"Text.";]' in book.source
    assert [(n["code"], n["detail"]) for n in book.notices] == [("paragraph", "zzz")]


def test_titles_running_head_and_introduction_come_from_the_header_lines():
    headers = (
        {"tag": "id", "content": "PSA Test"}, {"tag": "h", "content": "Psalms"},
        {"tag": "toc1", "content": "The Book of Psalms"}, {"tag": "mt2", "content": "The Book of"},
        {"tag": "mt1", "content": "Psalms"}, {"tag": "is1", "content": "Introduction"},
        {"tag": "ip", "content": "A \\bk hymn\\bk* book."}, {"tag": "io1", "content": "Book one"},
    )
    book = emit_book(_book([("1", "Text.")], openers={"1": "p"}, headers=headers))
    assert book.has_introduction is True
    assert '#book_start(titles: ((2, [#"The Book of";]), (1, [#"Psalms";]), ), running: [#"Psalms";])' in book.source
    assert '#isec(1)[#"Introduction";]\n#ip[#"A ";#bk[#"hymn";]#" book.";]\n#io(1em)[#"Book one";]\n' in book.source
    # The introduction is set in one column; the Scripture after it in the chosen number.
    assert "#set page(columns: 1)\n" in book.source
    assert "#pagebreak(weak: true)\n#set page(columns: bridge_columns)\n#chapter(" in book.source


def test_a_book_with_no_title_line_is_named_by_the_fallback():
    book = emit_book(_book([("1", "Text.")], openers={"1": "p"}, headers=({"tag": "id", "content": "RUT"},),
                           book_id="RUT", fallback="Ruth"))
    assert book.has_introduction is False
    assert '#book_start(titles: ((1, [#"Ruth";]), ), running: [#"Ruth";])' in book.source
    assert "#set page(columns: bridge_columns)\n#book_start" in book.source


def test_the_reader_names_the_content_it_drops():
    assert dropped_content_markers('a \\fig x|src="y"\\fig* b \\va 3\\va* c') == ("fig", "va")
    assert dropped_content_markers("plain \\wj text\\wj*") == ()


def test_philippians_is_emitted_whole(tamil_php_usfm):
    source = book_source_from_usfm(tamil_php_usfm)
    book = emit_book(source)
    assert (book.chapters, book.verses, book.has_introduction) == (4, 104, True)
    assert book.notices == ()
    body = book.source
    assert len(re.findall(r"#v\(", body)) == 104
    assert len(re.findall(r"#chapter\(", body)) == 4
    assert len(re.findall(r"#x\[", body)) == 11 and len(re.findall(r"#f\[", body)) == 4
    # Every word of every verse is in the document, in order.
    from tc_ai_bridge.usfm_verse import lift_verse

    printed = " ".join(_unquote(match) for match in _STRING.findall(_body(body)))
    printed = re.sub(r"\s+", " ", printed)
    cursor = 0
    for chapter in source.chapters:
        for _key, raw in chapter.verses:
            for word in lift_verse(raw).plain.split():
                found = printed.find(word, cursor)
                assert found != -1, word
                cursor = found + len(word)
