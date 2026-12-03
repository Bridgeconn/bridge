"""Where a word in an Indic script may be broken (#532): the syllable rule on a
few words a script, and what it must never do. No reader of these languages
has checked the lists; they pin the rule as written."""
from __future__ import annotations

import pytest

from tc_ai_bridge.indic_syllables import (
    MIN_AFTER, MIN_BEFORE, SOFT_HYPHEN, ZERO_WIDTH_SPACE, break_points, syllables, with_breaks,
)
from tc_ai_bridge.print_typst import BookSource, ChapterSource, build_document, emit_document


@pytest.mark.parametrize("word, expected", [
    # Malayalam: conjuncts stay whole; a chillu closes the syllable before it.
    ("ദൈവത്തിന്റെ", "ദൈ|വ|ത്തി|ന്റെ"),
    ("കല്പനപ്രകാരം", "ക|ല്പ|ന|പ്ര|കാ|രം"),
    ("വെളിപ്പെടുത്തിയ", "വെ|ളി|പ്പെ|ടു|ത്തി|യ"),
    ("പ്രസംഗത്താൽ", "പ്ര|സം|ഗ|ത്താൽ"),
    ("യേശുക്രിസ്തുവിന്റെ", "യേ|ശു|ക്രി|സ്തു|വി|ന്റെ"),
    # Tamil: a consonant with its pulli goes with the syllable before it.
    ("ஊழியக்காரர்களாகிய", "ஊ|ழி|யக்|கா|ரர்|க|ளா|கி|ய"),
    ("பரிசுத்தவான்கள்", "ப|ரி|சுத்|த|வான்|கள்"),
    ("கிறிஸ்து", "கி|றிஸ்|து"),
    # ... and one that opens the word goes with the syllable after it.
    ("ஸ்தோத்திரம்", "ஸ்தோத்|தி|ரம்"),
    # The two signs Tamil writes as one: ksha and sri.
    ("பக்ஷி", "ப|க்ஷி"),
    ("ஸ்ரீமான்", "ஸ்ரீ|மான்"),
    # Devanagari: a conjunct is one syllable; a final halant stays with it.
    ("परमेश्वर", "प|र|मे|श्व|र"),
    ("विश्वास", "वि|श्वा|स"),
    ("प्रेरित", "प्रे|रि|त"),
    ("जगत्", "ज|गत्"),
    # Punctuation and digits are one piece and are never cut into.
    ("വചനം,", "വ|ച|നം|,"),
    ("(കൃപയും)", "(|കൃ|പ|യും|)"),
])
def test_a_word_is_cut_into_orthographic_syllables(word, expected):
    assert "|".join(syllables(word)) == expected
    assert "".join(syllables(word)) == word


@pytest.mark.parametrize("word", [
    "ദൈവം", "ദാസനും", "യേശു", "கள்", "யூதர்கள்", "विश्वास", "God", "internationalization", "12345", "",
])
def test_a_short_word_and_a_word_in_no_indic_script_are_never_broken(word):
    assert break_points(word) == []
    assert with_breaks(word, SOFT_HYPHEN) == word


def test_a_break_leaves_two_syllables_on_each_side_and_none_inside_one():
    for word in ("യേശുക്രിസ്തുവിന്റെ", "പരിജ്ഞാനത്തിനുമായി,", "ஊழியக்காரர்களாகிய", "परमेश्वरविश्वासियों"):
        parts = syllables(word)
        edges = set()
        offset = 0
        for part in parts:
            offset += len(part)
            edges.add(offset)
        points = break_points(word)
        assert points and set(points) <= edges, word
        letters = [index for index, part in enumerate(parts) if 0x0900 <= ord(part[0]) <= 0x0D7F]
        for point in points:
            index = sorted(edges).index(point)   # the syllable that ends at this break
            assert len([i for i in letters if i <= index]) >= MIN_BEFORE, (word, point)
            assert len([i for i in letters if i > index]) >= MIN_AFTER, (word, point)
    # The comma is not a syllable: "…മായി," is not broken before its last one.
    assert with_breaks("പരിജ്ഞാനത്തിനുമായി,", "·").endswith("നു·മായി,")


def test_breaks_change_nothing_but_the_marks_they_add():
    text = "നമ്മുടെ  രക്ഷിതാവായ ദൈവത്തിന്റെ\tകല്പനപ്രകാരം, Paul (പൗലൊസ്) 1:1"
    for mark in (SOFT_HYPHEN, ZERO_WIDTH_SPACE):
        marked = with_breaks(text, mark)
        assert marked != text and marked.replace(mark, "") == text
    assert with_breaks(text, "") == text
    assert with_breaks("Only Latin words in this sentence.", SOFT_HYPHEN) == "Only Latin words in this sentence."


def test_breaks_go_into_paragraphs_and_notes_as_typst_is_written_and_never_into_the_document():
    source = BookSource(
        book_id="TIT", headers=({"tag": "mt", "content": "തീത്തൊസിന്നെഴുതിയലേഖനം"},),
        chapters=(ChapterSource(
            number="1",
            verses=(("1", "യേശുക്രിസ്തുവിന്റെ അപ്പൊസ്തലനുമായ\\f + \\fr 1:1 \\ft പരിജ്ഞാനത്തിനുമായി\\f*"),),
            headings={"1": [{"tag": "s", "text": "തീത്തൊസിന്റെക്രേത്തയിലെദൗത്യം"}]},
            openers={"1": "p"},
        ),),
    )
    document = build_document(source)
    plain = emit_document(document).source
    marked = emit_document(document, breaks=SOFT_HYPHEN).source
    assert SOFT_HYPHEN not in plain and SOFT_HYPHEN not in str(document)
    assert f'യേശു{SOFT_HYPHEN}ക്രി{SOFT_HYPHEN}സ്തു{SOFT_HYPHEN}വിന്റെ' in marked
    assert f'പരി{SOFT_HYPHEN}ജ്ഞാ' in marked                       # in the footnote too
    # A heading and the title are not broken.
    assert '#s(1)[#"തീത്തൊസിന്റെക്രേത്തയിലെദൗത്യം";]' in marked
    assert '[#"തീത്തൊസിന്നെഴുതിയലേഖനം";]' in marked
    assert marked.replace(SOFT_HYPHEN, "") == plain
