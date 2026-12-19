"""Find the part label (instrument, part number, key) in header or footer text.

Real headers rarely contain only the instrument: the work title, a tempo marking or the
composer often share the same line, and OCR adds typical errors. The instrument is
therefore searched as a term anywhere in a line, and part number and key are read only
from the words directly next to it.
"""
import re
import unicodedata
from collections import namedtuple

SCORE_NAMES = {"Full Score", "Partitur"}

_PITCHES = {"c": "C", "ut": "C", "do": "C", "b": "Bb", "bb": "Bb", "sib": "Bb", "8b": "Bb",
            "eb": "Eb", "es": "Eb", "mib": "Eb", "f": "F", "fa": "F"}
# Single letters are too common in OCR noise; they count only directly at the term or after "in".
_SHORT_PITCHES = {"b", "c", "f"}
# Keys written in front of the instrument, as in "Bb Clarinet" or "F Horn".
_KEY_BEFORE = {"b", "bb", "8b", "eb", "es", "c", "f"}
_ROMAN = {"i": "1", "ii": "2", "iii": "3", "iv": "4", "v": "5"}
_CONNECTORS = {"&", "+", "/", "-", "u", "und", "and", "e", "et", "y"}
_KEY_PREFIX = {"in", "en", "di"}
_CREDITS = {"arr", "arrangement", "bearb", "bearbeitung"}
_OPEN, _CLOSE = set("([{"), set(")]}")
_TOKEN = re.compile(r"[()\[\]{}&+/]|[^\s()\[\]{}&+/,;:|\"“”„«»]+")
_GLUED_KEY = re.compile(r"(?:in|en)?(8b|bb|b|8|c|es|eb|f)")


def fold(text):
    """Casefold and drop accents so that OCR variants like Flote and Flöte compare equal."""
    text = unicodedata.normalize("NFKD", text.casefold().replace("♭", "b"))
    return "".join(c for c in text if not unicodedata.combining(c))


def _normalize(line):
    line = fold(line)
    line = re.sub(r"\.(?=[^\W\d_])", ". ", line)  # 1.Trompete, I u.II
    return re.sub(r"hom(?=in|\b)", "horn", line)  # OCR reads "rn" as "m": Flügelhom


def edit_distance(a, b, limit):
    """Levenshtein distance, or limit + 1 as soon as it exceeds limit."""
    if abs(len(a) - len(b)) > limit:
        return limit + 1
    previous = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        current = [i]
        for j, cb in enumerate(b, 1):
            current.append(min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (ca != cb)))
        previous = current
    return previous[-1]


def vocabulary(mapping):
    """Every folded word of the instrument terms, so that they are not mistaken for a title."""
    return {word for entry in mapping for term in entry.get("Term", "").split(",")
            for word in re.findall(r"[^\W\d_]+", fold(term))}


class _Terms:
    def __init__(self, mapping, target_language):
        self.exact = []
        self.single = {}
        for entry in mapping:
            instrument = entry.get(target_language) or entry.get("English")
            if not instrument:
                continue
            for term in entry.get("Term", "").split(","):
                term = fold(term.strip())
                if not term:
                    continue
                abbreviation = term.endswith(".")
                words = tuple(term.rstrip(".").split())
                if words:
                    self.exact.append((words, abbreviation, instrument))
                    if len(words) == 1 and not abbreviation:
                        self.single.setdefault(words[0], instrument)
        self.exact.sort(key=lambda item: -len(item[0]))


def _tokens(line, terms):
    tokens = []
    for match in _TOKEN.finditer(_normalize(line)):
        raw = match.group()
        text = raw.strip(".-_~'`*!?°")
        dotted = raw.endswith(".")
        if not text and raw not in ("-",):
            continue
        # OCR glues the key to the instrument: Posaunein8b, Tubainc.
        for word in sorted(terms.single, key=len, reverse=True):
            rest = text[len(word):]
            if len(word) >= 4 and text.startswith(word) and rest and _GLUED_KEY.fullmatch(rest):
                key = _GLUED_KEY.fullmatch(rest).group(1)
                tokens += [(word, False), ("in", False), ("b" if key == "8" else key, False)]
                break
        else:
            if text.startswith("in") and _GLUED_KEY.fullmatch(text) and len(text) > 2:
                key = _GLUED_KEY.fullmatch(text).group(1)
                tokens += [("in", False), ("b" if key == "8" else key, False)]
            else:
                tokens.append((text or raw, dotted))
    return tokens


def _number(token):
    if token.isdigit() and 1 <= int(token) <= 9:
        return token
    return _ROMAN.get(token)


# OCR reads the roman I as l, t or |, and II as il, ll or it.
_OCR_NUMBERS = {"l": "1", "t": "1", "|": "1", "il": "2", "li": "2", "ll": "2", "it": "2",
                "lt": "2", "iil": "3", "ili": "3", "lll": "3", "iy": "4", "ly": "4", "lv": "4"}
# Numerals glued to the next word: "Iu." for "I u.", "Lin" for "I in".
_GLUED_NUMBER = re.compile(r"(iv|iy|ly|lv|[ilt|1]{1,3})(u|in)")
# A key glued to a numeral: "FI" for "F I".
_GLUED_PITCH = re.compile(r"(bb|b|c|es|eb|f)(iv|i{1,3})")


def _suffix(words):
    """Split numerals and keys that OCR glued together; mark numerals that were guessed."""
    tokens = []
    for word in words:
        glued = _GLUED_NUMBER.fullmatch(word)
        pitch = _GLUED_PITCH.fullmatch(word)
        if glued and not _number(word):
            tokens += [(glued.group(1), True), (glued.group(2), False)]
        elif pitch:
            tokens += [(pitch.group(1), False), (pitch.group(2), False)]
        else:
            tokens.append((word, False))
    return tokens


def _matches(tokens, terms):
    found = []
    used = set()
    words = [text for text, _ in tokens]
    for term, abbreviation, instrument in terms.exact:
        size = len(term)
        for start in range(len(words) - size + 1):
            span = set(range(start, start + size))
            if span & used or tuple(words[start:start + size]) != term:
                continue
            if abbreviation and not tokens[start + size - 1][1]:
                continue
            found.append((start, start + size, instrument, False))
            used |= span
    for index, word in enumerate(words):
        if index in used or len(word) < 5 or not word.isalpha():
            continue
        for term, instrument in terms.single.items():
            limit = 2 if len(term) >= 9 else 1
            if len(term) >= 6 and edit_distance(word, term, limit) <= limit:
                found.append((index, index + 1, instrument, True))
                used.add(index)
                break
    return sorted(found)


def _read_label(words, start, end):
    """Read part numbers and key next to the instrument at words[start:end].

    Returns (voice, key, guessed), or None when the term belongs to a credit such as "Arr.".
    """
    key = ""
    numbers = []
    guessed = False
    before = words[start - 1] if start else ""
    if before in _KEY_BEFORE:
        key = _PITCHES[before]
        before = words[start - 2] if start > 1 else ""
    if _number(before):
        numbers.append(_number(before))
    tokens = _suffix(words[end:end + 8])
    index = 0
    while index < len(tokens):
        word, glued = tokens[index]
        following = tokens[index + 1][0] if index + 1 < len(tokens) else ""
        number = _number(word) or (_OCR_NUMBERS.get(word) if index == 0 or numbers else None)
        if word in _KEY_PREFIX and not key and (following in _PITCHES or following == "8"):
            key = _PITCHES.get(following, "Bb")
            index += 2
        elif word in _PITCHES and not key and (word not in _SHORT_PITCHES or index == 0):
            key = _PITCHES[word]
            index += 1
        elif number:
            numbers.append(number)
            guessed = guessed or glued or not _number(word)
            index += 1
        elif (word in _CONNECTORS and numbers
              and (_number(following) or following in _OCR_NUMBERS)):
            # "I u. I" names the same part twice: one of the numerals was misread.
            guessed = guessed or (_number(following) or _OCR_NUMBERS[following]) == numbers[-1]
            index += 1
        elif (len(word) <= 3 and not key and index + 2 < len(tokens)
              and tokens[index + 1][0] in _KEY_PREFIX and tokens[index + 2][0] in _PITCHES):
            # An unreadable token between instrument and key is most likely a misread part number.
            key = _PITCHES[tokens[index + 2][0]]
            guessed = True
            index += 3
            break
        else:
            break
    if index < len(tokens) and tokens[index][0] in _CREDITS:
        return None
    voice = "+".join(sorted(set(numbers), key=int))
    return voice, key, guessed


Label = namedtuple("Label", "instrument voice key nested fuzzy guessed")


def find_labels(lines, target_language, mapping):
    """Return every Label found in the lines."""
    terms = _Terms(mapping, target_language)
    labels = []
    for line in lines:
        tokens = _tokens(line, terms)
        words = [text for text, _ in tokens]
        depth = []
        level = 0
        for word in words:
            level += word in _OPEN
            level = max(0, level - (word in _CLOSE))
            depth.append(level)
        for start, end, instrument, fuzzy in _matches(tokens, terms):
            parsed = _read_label(words, start, end)
            if parsed is None:
                continue
            voice, key, guessed = parsed
            # Terms such as "cor" also turn up in OCR noise: count them only with a number or key.
            if len("".join(words[start:end])) <= 3 and not (voice or key):
                continue
            labels.append(Label(instrument, voice, key, depth[start] > 0, fuzzy, guessed))
    return labels


def read_label(lines, target_language, mapping):
    """Return ((instrument, voice, key), doubtful) for the lines, or None when absent or ambiguous.

    Labels in parentheses name an alternative part and count only without another label.
    A label is doubtful when part numbers were guessed from OCR errors or when several
    copies of the label disagree, as on two-up sheets.
    """
    labels = find_labels(lines, target_language, mapping)
    for weaker in ("nested", "fuzzy"):
        if any(not getattr(label, weaker) for label in labels):
            labels = [label for label in labels if not getattr(label, weaker)]
    for label in labels:
        if label.instrument in SCORE_NAMES:
            return (label.instrument, "", ""), False
    instruments = {label.instrument for label in labels}
    if len(instruments) != 1:
        return None
    voices = {label.voice for label in labels if label.voice}
    keys = {label.key for label in labels if label.key}
    numbers = sorted({n for voice in voices for n in voice.split("+")}, key=int)
    doubtful = any(label.guessed for label in labels) or len(voices) > 1 or len(keys) > 1
    return (instruments.pop(), "+".join(numbers), keys.pop() if len(keys) == 1 else ""), doubtful


def part_label(lines, target_language, mapping):
    """Return one (instrument, voice, key) for the lines, or None when absent or ambiguous."""
    found = read_label(lines, target_language, mapping)
    return found[0] if found else None
