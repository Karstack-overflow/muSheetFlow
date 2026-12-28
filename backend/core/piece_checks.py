"""Question a suggested title or name that nearly matches something already known.

The file name shows misread letters in the title, names the user has confirmed show those in composer
and arranger. Neither is ever entered by itself: the field becomes unsure and offers the other
spelling. The checks run whenever the details are read, so nothing has to be recognized again.
"""
from difflib import SequenceMatcher
from functools import lru_cache
import json
from pathlib import Path
import re
import unicodedata

from core.part_labels import fold
from core.title_recognition import Suggestion

_SIMILAR = 0.84  # Of 1. One wrong letter in a name of seven, two in a longer one.
_MIN_LETTERS = 6  # Shorter words resemble each other too easily.
_WORD = re.compile(r"[^\W\d_]+|\d+")
_FILE_WORDS = set("scan scans scanned image img page seite seiten dokument document unbenannt untitled kopie copy "
                  "noten datei file".split())
_PLAIN_UMLAUT = re.compile(r"(?<=[aou])e")


def _nfc(text):
    return unicodedata.normalize("NFC", text)


def _letters(text):
    return "".join(_WORD.findall(fold(text)))


def _words(text):
    return f" {' '.join(_WORD.findall(fold(text)))} "


def _marks(text):
    """How many letters carry an accent or umlaut."""
    return sum(bool(unicodedata.decomposition(c)) for c in _nfc(text) if c.isalpha())


def _similar(a, b):
    if min(len(a), len(b)) < _MIN_LETTERS:
        return 0
    matcher = SequenceMatcher(None, a, b, autojunk=False)
    return matcher.ratio() if matcher.quick_ratio() >= _SIMILAR else 0


def _with_marks(text, other):
    """The text with the accents and umlauts of the other spelling, "oe" counting as "ö".

    None if the two differ in more than that.
    """
    letters, i, result = "".join(_WORD.findall(_nfc(other))), 0, []
    for word in re.split(f"({_WORD.pattern})", _nfc(text)):
        if not _WORD.fullmatch(word):
            result.append(word)
            continue
        for at, char in enumerate(word):
            known = letters[i:i + 1]
            if not known or fold(char) != fold(known):
                return None
            i += 1
            following = word[at + 1:at + 2]
            if fold(char) in ("a", "o", "u") and fold(letters[i:i + 1]) == "e" and fold(following) != "e":
                known, i = {"a": "ä", "o": "ö", "u": "ü"}[fold(char)], i + 1
            if _marks(known) and known.casefold() != char.casefold():
                # OCR reads "ü" inside a word as a capital "U".
                upper = char.isupper() and (at == 0 or word.isupper())
                char = known.upper() if upper else known.lower()
            result.append(char)
    return "".join(result) if i == len(letters) else None


@lru_cache(maxsize=4096)
def title_in_filename(title, stem):
    """How the file name spells the title if one of the two has an error. Empty if they agree or do not compare."""
    title, stem = _nfc(title), _nfc(stem)
    words, count = list(_WORD.finditer(stem)), len(_WORD.findall(title))
    letters = _letters(title)
    if len(letters) < _MIN_LETTERS:
        return ""
    best, spelling = 0, ""
    for start in range(len(words)):
        # OCR glues or tears words, so the number of words may differ.
        for end in range(start + max(1, count - 2), min(len(words), start + count + 2) + 1):
            text = stem[words[start].start():words[end - 1].end()].replace("_", " ")
            found = _letters(text)
            if _PLAIN_UMLAUT.sub("", found) == _PLAIN_UMLAUT.sub("", letters):
                marked = _with_marks(title, text)
                if marked and marked != title:
                    return marked
                glued = found == letters and end - start > count and _marks(text) >= _marks(title)
                return text if glued else ""
            # The file name leaves out words of the title, or the title some of the file name.
            if _words(text) in _words(title) or _words(title) in _words(text):
                continue
            similarity = _similar(letters, found)
            if similarity >= _SIMILAR and similarity > best:
                best, spelling = similarity, text
    return spelling


@lru_cache(maxsize=65536)
def _name_similarity(name, known):
    """1 for the same letters without the accents of the known name, 0 if the names do not compare."""
    if _letters(name) == _letters(known):
        return 1 if _marks(known) > _marks(name) else 0
    similarity = _similar(_letters(name), _letters(known))
    return similarity if similarity >= _SIMILAR else 0


def similar_name(name, names):
    """The confirmed name that this one is most likely a misreading of, or an empty text."""
    if not name or name in names:
        return ""
    similarity, known = max(((_name_similarity(name, known), known) for known in names), default=(0, ""))
    return known if similarity else ""


def title_of_filename(stem):
    """The file name as a title to choose, or an empty text for names given by a scanner."""
    text = re.sub(r"\s*\(\d+\)$", "", _nfc(stem).replace("_", " ")).strip()
    words = [word for word in _WORD.findall(text) if word.isalpha()]
    return text if any(len(word) >= 4 and fold(word) not in _FILE_WORDS for word in words) else ""


def check_field(field, suggestion, stem, names):
    """The suggestion as it is, or unsure with the other spelling as its alternative."""
    value = suggestion.value
    if not value:
        if field == "title" and not suggestion.alternative and (offered := title_of_filename(stem)):
            return suggestion.model_copy(update={"alternative": offered})  # Stays empty until the user takes it.
        return suggestion
    if field == "title":
        other, reason = title_in_filename(value, stem), "filename_differs"
    else:
        other, reason = similar_name(value, names), "similar_name"
    if not other:
        return suggestion
    reasons = [*suggestion.reasons, reason] if suggestion.status == "unsure" else [reason]
    return Suggestion(value=value, status="unsure", reasons=reasons, alternative=other)


@lru_cache(maxsize=8192)
def _names_of(path, modified):
    try:
        entered = json.loads(path.read_bytes())["entered"]
        return tuple(name for field in ("composer", "arranger") if (name := entered.get(field)))
    except (OSError, ValueError, KeyError, AttributeError, TypeError):
        return ()


def confirmed_names(uploads):
    """Composers and arrangers entered or confirmed in any project, in alphabetical order."""
    names = set()
    for path in Path(uploads).glob("*/.piece-details/*.json"):
        try:
            names.update(_names_of(path, path.stat().st_mtime_ns))
        except FileNotFoundError:
            continue  # Its PDF was deleted meanwhile.
    return tuple(sorted(names, key=lambda name: (fold(name), name)))
