"""Compare a spoken or typed answer with the expected vocabulary."""

from __future__ import annotations

import re
import unicodedata

_LEADING = {
    "en": ("to ", "the ", "a ", "an "),
    "de": ("der ", "die ", "das ", "ein ", "eine ", "einen ", "sich "),
}
_NUMBERS = {
    "en": [
        "zero", "one", "two", "three", "four", "five", "six",
        "seven", "eight", "nine", "ten", "eleven", "twelve",
    ],
    "de": [
        "null", "eins", "zwei", "drei", "vier", "fuenf", "sechs",
        "sieben", "acht", "neun", "zehn", "elf", "zwoelf",
    ],
}
_UMLAUTS = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"})
_BRACKETS = re.compile(r"\([^)]*\)|\[[^\]]*\]")
_HARD_SEPARATORS = re.compile(r"[;/|→]")
_GAP = re.compile(r"…|\.{3}")


def lang_key(language: str) -> str:
    """Return 'de' or 'en' for a language code such as 'en-GB'."""
    return "de" if language.lower().startswith("de") else "en"


def normalize(text: str, language: str) -> str:
    """Reduce an answer to the form that is compared."""
    lang = lang_key(language)
    value = _BRACKETS.sub(" ", text.lower())
    value = value.translate(_UMLAUTS)
    value = unicodedata.normalize("NFKD", value)
    value = "".join(ch for ch in value if not unicodedata.combining(ch))
    value = re.sub(r"[’'`´]", "", value)
    value = re.sub(r"[^a-z0-9 ]", " ", value)
    tokens = [
        _NUMBERS[lang][int(tok)] if tok.isdigit() and int(tok) <= 12 else tok
        for tok in value.split()
    ]
    value = " ".join(tokens)
    for prefix in _LEADING[lang]:
        if value.startswith(prefix) and len(value) > len(prefix):
            value = value[len(prefix) :]
            break
    return value.strip()


def _alternatives(expected: str) -> list[str]:
    """Split an entry such as 'wo, wohin' into the answers it lists.

    A whole sentence ('No, thank you.') keeps its commas.
    """
    plain = _BRACKETS.sub(" ", expected).strip()
    is_sentence = plain.rstrip(" ,").endswith((".", "!", "?"))
    parts = [expected]
    for part in _HARD_SEPARATORS.split(plain):
        parts.append(part)
        if not is_sentence:
            parts.extend(part.split(","))
    # "(to) go" also counts when the bracket content is spoken.
    parts.append(re.sub(r"[()\[\]]", " ", expected))
    return parts


def accepted(expected: str, language: str) -> set[str]:
    """Return every normalized form that counts as right."""
    forms = {
        normalize(part, language)
        for part in _alternatives(expected)
        if not _GAP.search(part)
    }
    forms.discard("")
    return forms


def _patterns(expected: str, language: str) -> list[re.Pattern[str]]:
    """Build patterns for entries with a gap, e.g. 'What does … mean?'.

    The gap may be left out or filled with up to four words.
    """
    patterns = []
    for part in _alternatives(expected):
        if not _GAP.search(part):
            continue
        pieces = [normalize(piece, language) for piece in _GAP.split(part)]
        if not any(pieces):
            continue
        regex = ""
        for index, piece in enumerate(pieces):
            if index:
                regex += r"(?: \w+){0,4}"
            if piece:
                regex += (" " if regex else "") + re.escape(piece)
        patterns.append(re.compile(regex.replace("  ", " ")))
    return patterns


def _distance(a: str, b: str) -> int:
    """Levenshtein distance."""
    if a == b:
        return 0
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def check(
    answer: str, expected: str, language: str, also: tuple[str, ...] = ()
) -> tuple[bool, bool]:
    """Return (correct, close) for an answer.

    `also` lists further entries that are just as right, e.g. 'have to'
    when 'must' is asked for with the same German word.
    """
    given = normalize(answer, language)
    if not given:
        return False, False
    forms: set[str] = set()
    patterns: list[re.Pattern[str]] = []
    for entry in (expected, *also):
        forms |= accepted(entry, language)
        patterns += _patterns(entry, language)
    # Spaces do not matter: "ice cream" and "icecream", "P E" and "PE".
    squeezed = given.replace(" ", "")
    if any(squeezed == form.replace(" ", "") for form in forms):
        return True, False
    if any(pattern.fullmatch(given) for pattern in patterns):
        return True, False
    close = any(len(form) >= 5 and _distance(given, form) == 1 for form in forms)
    return False, close
