"""Where a word in an Indic script may be broken at the end of a line (#532).

The print preview sets justified text in narrow columns. Typst can hyphenate
the languages it carries patterns for; it has none for Malayalam, Tamil, Hindi
and the other Indic scripts, so a long word there can only move to the next
line whole, and the line it left is stretched: wide gaps between the words.
This module says where such a word may be split, so the typesetter has a
choice.

The rule is the **orthographic syllable**, by rule and with no word list:

- a consonant, the consonants joined to it by a virama (a conjunct), its vowel
  sign and its modifiers (anusvara, visarga, candrabindu, nukta) are one
  syllable and are never separated;
- a consonant that carries only a virama, with nothing joined to it (a Tamil
  consonant with its pulli, a final halant), and a Malayalam chillu belong to
  the syllable **before** them, so no line begins with one;
- a zero-width joiner or non-joiner stays with what it follows.

A break is offered between two syllables only when it leaves at least
`MIN_BEFORE` syllables on the first line and `MIN_AFTER` on the next, in a word
of at least `MIN_SYLLABLES`. The typesetter then breaks there only if the
paragraph is better for it.

What this is not: a division by meaning. Splitting a word into root and
suffix needs a dictionary for each language. Nor has a reader of these
languages checked the rule; the tests pin it on a few words a script.

It works on plain words of visible text. It reads no USFM and is given none.
"""
from __future__ import annotations

import unicodedata

# Devanagari through Malayalam: the nine scripts Bridge ships a print font for.
_FIRST, _LAST = 0x0900, 0x0D7F
_ZWJ, _ZWNJ = "‍", "‌"
_TAMIL = range(0x0B80, 0x0C00)
_MALAYALAM = range(0x0D00, 0x0D80)
_CHILLU = range(0x0D7A, 0x0D80)
# The two conjuncts Tamil writes as one sign: KA + pulli + SSA, and SA + pulli + RA + II (sri).
_TAMIL_KA, _TAMIL_SSA, _TAMIL_SA, _TAMIL_RA, _TAMIL_II = "க", "ஷ", "ஸ", "ர", "ீ"

MIN_SYLLABLES = 4
MIN_BEFORE = 2
MIN_AFTER = 2

SOFT_HYPHEN = "­"       # a break that draws a hyphen
ZERO_WIDTH_SPACE = "​"  # a break that draws nothing


def _indic(char: str) -> bool:
    return _FIRST <= ord(char) <= _LAST


def _virama(char: str) -> bool:
    return unicodedata.combining(char) == 9


def _mark(char: str) -> bool:
    return unicodedata.category(char) in ("Mn", "Mc", "Me")


def _letter(char: str) -> bool:
    return _indic(char) and unicodedata.category(char) == "Lo"


def _joins(cluster: str, char: str, following: str) -> bool:
    """Whether `char`, a letter, is written as part of `cluster` (a conjunct)."""
    if not cluster:
        return False
    last = cluster[-1]
    if ord(char) in _TAMIL:
        # Tamil shows a virama as a dot and joins nothing, but for two signs.
        if not _virama(last) or len(cluster) < 2:
            return False
        base = cluster[-2]
        return (base == _TAMIL_KA and char == _TAMIL_SSA) or (
            base == _TAMIL_SA and char == _TAMIL_RA and following == _TAMIL_II)
    if _virama(last):
        return True
    # Virama + ZWJ asks for a half form, which joins; in Malayalam the same
    # pair is the older spelling of a chillu, which does not.
    if last == _ZWJ and len(cluster) >= 2 and _virama(cluster[-2]):
        return ord(char) not in _MALAYALAM
    return False


def _dead(cluster: str) -> bool:
    """A consonant that stands with only its virama, or a chillu: it closes the
    syllable before it and never opens a line."""
    letters = [char for char in cluster if _letter(char)]
    if len(letters) != 1:
        return False
    if ord(letters[0]) in _CHILLU:
        return True
    tail = cluster.rstrip(_ZWJ + _ZWNJ)
    return bool(tail) and _virama(tail[-1])


def syllables(word: str) -> list[str]:
    """`word` cut into orthographic syllables; joined again they are `word`.
    A run of other characters (Latin letters, digits, punctuation) is one
    piece, so nothing is ever cut inside it."""
    clusters: list[str] = []
    for index, char in enumerate(word):
        following = word[index + 1] if index + 1 < len(word) else ""
        if clusters and (_mark(char) or char in (_ZWJ, _ZWNJ)):
            clusters[-1] += char
        elif _letter(char):
            if clusters and _letter_cluster(clusters[-1]) and _joins(clusters[-1], char, following):
                clusters[-1] += char
            else:
                clusters.append(char)
        elif clusters and not _letter_cluster(clusters[-1]) and not _indic(char):
            clusters[-1] += char   # more of the same run of other characters
        else:
            clusters.append(char)

    merged: list[str] = []
    carry = ""   # a dead consonant at the very start goes with what follows it
    for cluster in clusters:
        if _letter_cluster(cluster) and _dead(cluster):
            if merged and _letter_cluster(merged[-1]):
                merged[-1] += cluster
            else:
                carry += cluster
            continue
        merged.append(carry + cluster)
        carry = ""
    if carry:
        merged.append(carry)
    return merged


def _letter_cluster(cluster: str) -> bool:
    return bool(cluster) and _indic(cluster[0])


def break_points(word: str) -> list[int]:
    """The offsets in `word` where a line may end, in order. Empty for a short
    word and for a word in no Indic script."""
    parts = syllables(word)
    if sum(1 for part in parts if _letter_cluster(part)) < MIN_SYLLABLES:
        return []
    points: list[int] = []
    offset = 0
    for index, part in enumerate(parts[:-1]):
        offset += len(part)
        before = sum(1 for piece in parts[:index + 1] if _letter_cluster(piece))
        after = sum(1 for piece in parts[index + 1:] if _letter_cluster(piece))
        if (before >= MIN_BEFORE and after >= MIN_AFTER
                and _letter_cluster(part) and _letter_cluster(parts[index + 1])):
            points.append(offset)
    return points


def with_breaks(text: str, mark: str) -> str:
    """`text` with `mark` put at every place a word may be broken. Spaces and
    everything else are left exactly as they were."""
    if not mark or not any(_indic(char) for char in text):
        return text
    out: list[str] = []
    word: list[str] = []

    def flush() -> None:
        if not word:
            return
        token = "".join(word)
        cursor = 0
        for point in break_points(token):
            out.append(token[cursor:point])
            out.append(mark)
            cursor = point
        out.append(token[cursor:])
        word.clear()

    for char in text:
        if char.isspace():
            flush()
            out.append(char)
        else:
            word.append(char)
    flush()
    return "".join(out)
