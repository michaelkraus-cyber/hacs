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
_SEPARATORS = re.compile(r"[;/|,]")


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


def accepted(expected: str, language: str) -> set[str]:
    """Return every normalized form that counts as right."""
    forms = {normalize(expected, language)}
    for part in _SEPARATORS.split(_BRACKETS.sub(" ", expected)):
        forms.add(normalize(part, language))
    # "(to) go" also counts when the bracket content is spoken.
    forms.add(normalize(re.sub(r"[()\[\]]", " ", expected), language))
    forms.discard("")
    return forms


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


def check(answer: str, expected: str, language: str) -> tuple[bool, bool]:
    """Return (correct, close) for an answer."""
    given = normalize(answer, language)
    if not given:
        return False, False
    forms = accepted(expected, language)
    if given in forms:
        return True, False
    close = any(len(form) >= 5 and _distance(given, form) == 1 for form in forms)
    return False, close
