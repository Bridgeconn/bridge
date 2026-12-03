"""The print document (#532): the plain data between a book's stored text and
the Typst written from it. Building one, and writing Typst from it. No compile
here."""
from __future__ import annotations

from tc_ai_bridge.indic_syllables import SOFT_HYPHEN
from tc_ai_bridge.print_typst import BookSource, ChapterSource, build_document, emit_book, emit_document
from tests.support.print_preview import book_source_from_usfm


def _source():
    return BookSource(
        book_id="PSA",
        headers=({"tag": "mt", "content": "Psalms"}, {"tag": "ip", "content": "A hymn book."}),
        chapters=(ChapterSource(
            number="1",
            verses=(("1", "Blessed\\f + \\fr 1:1 \\ft Or happy\\f* is the \\nd Lord\\nd*.\n\\q2 Second line."),
                    ("2", "Next verse.")),
            headings={"1": [{"tag": "s", "text": "The two ways"}]},
            openers={"1": "q1"},
        ),),
    )


def test_a_book_becomes_blocks_of_runs():
    document = build_document(_source())
    assert document["bookId"] == "PSA"
    assert document["titles"] == [{"level": 1, "runs": [{"t": "text", "text": "Psalms"}]}]
    assert [(block["kind"], block.get("fn")) for block in document["blocks"]] == [
        ("para", "ip"), ("chapter", None), ("heading", "s"), ("para", "q"), ("para", "q"),
    ]
    first, second = document["blocks"][3], document["blocks"][4]
    assert first["level"] == 1 and second["level"] == 2
    assert first["runs"] == [
        {"t": "verse", "number": "1", "first": True},
        {"t": "text", "text": "Blessed"},
        {"t": "note", "kind": "f", "parts": [{"fn": "fr", "text": "1:1 "}, {"fn": "ft", "text": "Or happy"}]},
        {"t": "text", "text": " is the "},
        {"t": "text", "text": "Lord", "styles": ["nd"]},
        {"t": "text", "text": "."},
    ]
    # The space between two verses of one paragraph is a run of text.
    assert second["runs"] == [
        {"t": "text", "text": "Second line."}, {"t": "text", "text": " "},
        {"t": "verse", "number": "2"}, {"t": "text", "text": "Next verse."},
    ]


def test_the_typst_is_written_from_the_document_and_from_nothing_else(tamil_php_usfm):
    for source in (_source(), book_source_from_usfm(tamil_php_usfm)):
        assert emit_document(build_document(source)).source == emit_book(source).source
        broken = emit_book(source, breaks=SOFT_HYPHEN).source
        assert emit_document(build_document(source), breaks=SOFT_HYPHEN).source == broken
        # The break marks are all that differs.
        assert broken.replace(SOFT_HYPHEN, "") == emit_book(source).source
    typst = emit_book(_source()).source
    assert ('#q(1em)[#v("1", first: true)#"Blessed";#f[#fr[#"1:1 ";] #ft[#"Or happy";]]#" is the ";'
            '#nd[#"Lord";]#".";]') in typst
    assert '\n#q(2em)[#"Second line.";#" ";#v("2")#"Next verse.";]' in typst


def test_a_centred_paragraph_is_not_broken_any_more_than_a_heading(tamil_php_usfm):
    source = book_source_from_usfm(tamil_php_usfm)
    document = build_document(source)
    assert SOFT_HYPHEN in emit_document(document, breaks=SOFT_HYPHEN).source
    for block in document["blocks"]:
        if block["kind"] == "para":
            block["fn"] = "pc"
            block.pop("level", None)
    assert SOFT_HYPHEN not in emit_document(document, breaks=SOFT_HYPHEN).source
