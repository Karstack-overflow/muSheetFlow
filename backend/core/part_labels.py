"""Find the part label (instrument, part number, key) in header or footer text.

Real headers rarely contain only the instrument: the work title, a tempo marking or the
composer often share the same line, and OCR adds typical errors. The instrument is
therefore searched as a term anywhere in a line, and part number and key are read only
from the words directly next to it.
"""
import re
import unicodedata
from collections import namedtuple
from functools import lru_cache

from core.clefs import UNPITCHED

SCORE_NAMES = {"Full Score", "Partitur"}
# Parts of flexible editions, "1. Stimme in B", played by whichever instruments fit.
OPEN_NAMES = {"Stimme", "Part", "Begleitung", "Accompaniment"}
# General names under which a part lists its drums: "Schlagzeug: kleine Trommel, Becken".
_DRUM_PARTS = {"Schlagzeug", "Drum Set", "Percussion"}
# Instruments whose last or first word names another one. Unless a mapping has a term for
# them they stay unread, so that nobody files an English horn as a horn unnoticed.
_OTHER_INSTRUMENTS = (
    "bass trumpet", "trompette basse", "tromba bassa", "alto horn", "bass flugelhorn",
    "bass drum", "tenor drum", "bass guitar", "string bass", "bass saxophone", "bass flute", "alto flute",
    "contrabass clarinet", "contra alto clarinet", "contralto clarinet", "tenor tuba",
    "english horn", "cor anglais", "tenor horn", "basset horn", "post horn",
)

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
_PLURALS = ("s", "es", "n", "en")
_OPEN, _CLOSE = set("([{"), set(")]}")
_TOKEN = re.compile(r"[()\[\]{}&+/|]|[^\s()\[\]{}&+/,;:|\"“”„«»]+")
_GLUED_KEY = re.compile(r"(?:in|en)?(8b|bb|b|8|c|es|eb|f)")
_GLUED_DIGIT = re.compile(r"([1-8])(u|in)?")
# A superscript flat after the key letter is often read as >, e or a quote: "in E>", "in Be".
_FLAT_KEY = re.compile(r"([b8e])[>»°º'’e]")
# Publisher names in copyright lines resemble instruments: "Edition Hohner" and Hörner.
_COPYRIGHT = re.compile(r"©|\(c\)|copyright|verlag|edition|gmbh|rights|rechte")
# The clef printed with a part, as in "Baritone B.C.", is neither a key nor a bass.
_CLEF_NOTE = re.compile(r"(?<!in )\b[bt]\.\s?c\b\.?|\b(?:bass|treble|violin)[ -]?(?:clef|schlussel)\b")
# Letters that OCR swaps in short words such as Flöte read as "Fiöte".
_CONFUSABLE = {frozenset("il"), frozenset("l1"), frozenset("lt"), frozenset("o0")}


def fold(text):
    """Casefold and drop accents so that OCR variants like Flote and Flöte compare equal."""
    text = unicodedata.normalize("NFKD", text.casefold().replace("♭", "b").replace("ı", "i"))
    return "".join(c for c in text if not unicodedata.combining(c))


def _normalize(line):
    line = fold(line)
    line = _CLEF_NOTE.sub(" ", line)
    line = re.sub(r"\b([1-8])\.\s?([1-8])\.(?!\d)", r"\1/\2. ", line)  # 3.4. Horn
    line = re.sub(r"\bsolo-", "solo ", line)
    line = re.sub(r"\.(?=[^\W\d_])", ". ", line)  # 1.Trompete, I u.II
    line = re.sub(r"(?<=[^\W\d_]):(?=[^\W\d_])", "-", line)  # Alt:Saxophon read for Alt-Saxophon
    line = re.sub(r"(?<![^\W\d_])(b|bb|es|eb|f|c)-(?=[^\W\d_]{4})", r"\1 ", line)  # B-Klarinette
    line = re.sub(r"\b(\d)(b|es) ", r"\1 \2 ", line)  # "1B-Klarinette"
    line = re.sub(r"\b([1-4])b$", r"\1 b", line)  # "Tenorhorn 1B"
    line = re.sub(r"\b(b|c|es|f)[29]:", r"\1", line)  # A bass clef glued to the key: "C2:"
    line = re.sub(r"(?:(?<=\d)|\b)u\.(?=\d)", " u ", line)  # 1u.2
    line = re.sub(r"\b([2-8])(in|u)\b", r"\1 \2", line)  # "3in B"
    line = re.sub(r"\bbab\b", "bass", line)  # OCR reads ß as B: "BaB"
    return re.sub(r"(?<=[^\W\d_])hom(?=in|\b)", "horn", line)  # OCR reads "rn" as "m": Flügelhom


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
    def __init__(self, entries):
        self.exact = []
        self.single = {}
        for instrument, names in entries:
            for term in names.split(","):
                term = fold(term.strip())
                if not term:
                    continue
                abbreviation = term.endswith(".")
                words = tuple(word.rstrip(".") for word in term.split())
                if words:
                    self.exact.append((words, abbreviation, instrument))
                    if len(words) == 1 and not abbreviation:
                        self.single.setdefault(words[0], instrument)
        # The sort is stable, so terms of the mapping come before these.
        self.exact += [(tuple(term.split()), False, None) for term in _OTHER_INSTRUMENTS]
        self.exact.sort(key=lambda item: -len(item[0]))
        # OCR glues only longer words to a key or number; the longest one that fits counts.
        self.gluing = sorted((word for word in self.single if len(word) >= 4), key=len, reverse=True)


@lru_cache(maxsize=8)
def _prepared_terms(entries):
    return _Terms(entries)


def _terms(mapping, target_language):
    """The search terms of a mapping. Preparing them takes longer than reading a label."""
    named = ((entry.get(target_language) or entry.get("English"), entry.get("Term", "")) for entry in mapping)
    return _prepared_terms(tuple((instrument, names) for instrument, names in named if instrument))


def _tokens(line, terms):
    tokens = []
    for match in _TOKEN.finditer(_normalize(line)):
        raw = match.group()
        text = raw.strip(".-_~'`*!?°")
        dotted = raw.endswith(".")
        if not text and raw not in ("-",):
            continue
        # OCR glues a roman I to the instrument: "ITROMPETE".
        if text[:1] in ("i", "1") and len(text) >= 7 and text[1:] in terms.single:
            tokens += [("1", False), (text[1:], dotted)]
            continue
        # OCR glues the key or number to the instrument: Posaunein8b, Tubainc, Flote2, Tuba1u.
        for word in terms.gluing:
            rest = text[len(word):]
            if not rest or not text.startswith(word):
                continue
            number = _GLUED_DIGIT.fullmatch(rest)
            if number:
                tokens += [(part, False) for part in (word, *number.groups()) if part]
                break
            # "Basses" is a plural, not a bass in Es.
            if _GLUED_KEY.fullmatch(rest) and not (rest == "es" and word.endswith("s")):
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


def _key_after_prefix(token):
    if token in _PITCHES:
        return _PITCHES[token]
    if token == "8":
        return "Bb"
    flat = _FLAT_KEY.fullmatch(token)
    return {"b": "Bb", "8": "Bb", "e": "Eb"}[flat.group(1)] if flat else None


def _confusable(word, term):
    """True if the words differ in one letter that OCR commonly confuses."""
    differences = [(a, b) for a, b in zip(word, term) if a != b]
    return (len(word) == len(term) and len(differences) == 1
            and frozenset(differences[0]) in _CONFUSABLE)


# No band part is numbered 9: OCR reads a printed bass clef as "9:".
_BASS_CLEF = "9"
_ORDINAL = re.compile(r"([1-8])(?:st|nd|rd|th|er|e|o|º)")


def _number(token):
    if token.isdigit() and 1 <= int(token) <= 8:
        return token
    if _ORDINAL.fullmatch(token):  # 1st, 2nd, 1er, 2e
        return token[0]
    return _ROMAN.get(token)


# OCR reads the roman I as l, t or |, and II as il, ll or it.
_OCR_NUMBERS = {"l": "1", "t": "1", "|": "1", "il": "2", "li": "2", "ll": "2", "it": "2",
                "lt": "2", "iil": "3", "ili": "3", "lll": "3", "ill": "3", "iy": "4", "ly": "4", "lv": "4"}
# Numerals glued to the next word: "Iu." for "I u.", "Lin" for "I in".
_GLUED_NUMBER = re.compile(r"(iv|iy|ly|lv|[ilt|1]{1,3})['’]?(u|in)")
# A key glued to a numeral: "FI" for "F I".
_GLUED_PITCH = re.compile(r"(bb|b|c|es|eb|f)(iv|i{1,3})")
# A roman numeral right behind the instrument, often glued to the key: "IB" for "I B". OCR joins
# its strokes: "HB" for "II B", "DI B", "HI C" and "IMI F" for III.
_ROMAN_AND_KEY = re.compile(r"(?!m)(iv|[ihdml]{1,4})(bb|b|c|es|eb|f)?")
_STROKES = str.maketrans({"h": "ii", "d": "ii", "m": "i", "l": "i"})
_ITALIAN_PITCHES = {"do", "fa", "sib", "mib"}


def _suffix(words):
    """Split numerals and keys that OCR glued together; mark numerals that were guessed."""
    tokens = []
    if words and words[0] not in _PITCHES and not (words[0] == "di" and set(words[1:2]) & _ITALIAN_PITCHES):
        numeral = _ROMAN_AND_KEY.fullmatch(words[0])
        number = numeral and numeral.group(1).translate(_STROKES)
        if number in _ROMAN and (numeral.group(2) or (words[1:] and words[1] in _PITCHES)):
            tokens = [(number, number != numeral.group(1))] + [(numeral.group(2), False)] * bool(numeral.group(2))
            words = words[1:]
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


def _plural_of(word, singular):
    return any(word == singular + end for end in _PLURALS) and len(singular) >= 4


def _same_term(words, term):
    """Words name the term, the last of several words also in plural: "Alto Saxophones"."""
    if tuple(words) == term:
        return True
    return (len(term) > 1 and tuple(words[:-1]) == term[:-1]
            and _plural_of(words[-1], term[-1]))


def _matches(tokens, terms):
    found = []
    used = set()
    words = [text for text, _ in tokens]
    for term, abbreviation, instrument in terms.exact:
        size = len(term)
        for start in range(len(words) - size + 1):
            span = set(range(start, start + size))
            if span & used or not _same_term(words[start:start + size], term):
                continue
            if abbreviation and not tokens[start + size - 1][1]:
                continue
            found.append((start, start + size, instrument, False))
            used |= span
    for index, word in enumerate(words):
        if index in used:
            continue
        # Plurals name a part for several players: Flutes, Oboes, Flöten, Klarinetten.
        stem = next((term for term in (word[:-len(end)] for end in _PLURALS if word.endswith(end))
                     if term in terms.single and _plural_of(word, term)), None)
        if stem:
            found.append((index, index + 1, terms.single[stem], False))
            used.add(index)
    for index, word in enumerate(words):
        if index in used or len(word) < 5 or not word.isalpha():
            continue
        for term, instrument in terms.single.items():
            limit = 2 if len(term) >= 9 else 1
            if ((len(term) >= 6 and edit_distance(word, term, limit) <= limit)
                    or _confusable(word, term)):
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
    if start and words[start - 1] in _KEY_BEFORE:
        key = _PITCHES[words[start - 1]]
        start -= 1
    # Numbers before the instrument, also joined ones as in "1/2. Horn" or "2./3. Tenorhorn".
    index = start - 1
    while index >= 0 and _number(words[index]):
        numbers.append(_number(words[index]))
        if index >= 2 and words[index - 1] in _CONNECTORS and _number(words[index - 2]):
            index -= 2
        else:
            break
    guessed = _BASS_CLEF in words[max(0, start - 3):start]
    if not numbers and start == 1 and words[0] == "ist":
        numbers.append("1")  # "1st Trombone"
    elif not numbers and start == 1 and words[0] in _OCR_NUMBERS:
        # A roman numeral at the start of the line, read as l or |: "L FLUGELHORN".
        numbers.append(_OCR_NUMBERS[words[0]])
        guessed = True
    tokens = _suffix(words[end:end + 8])
    index = 0
    while index < len(tokens):
        word, glued = tokens[index]
        following = tokens[index + 1][0] if index + 1 < len(tokens) else ""
        number = _number(word) or (_OCR_NUMBERS.get(word) if index == 0 or numbers else None)
        if word in _KEY_PREFIX and not key and _key_after_prefix(following):
            key = _key_after_prefix(following)
            index += 2
        elif word in _PITCHES and not key and (
                word not in _SHORT_PITCHES or index == 0 or _number(tokens[index - 1][0])):
            key = _PITCHES[word]
            index += 1
        elif word == _BASS_CLEF:
            # After the key it is the clef; next to part numbers one of them was misread.
            guessed = guessed or not key or tokens[index - 1][0] in _CONNECTORS
            index += 1
        elif (word in _OPEN and not key and following in _PITCHES
              and index + 2 < len(tokens) and tokens[index + 2][0] in _CLOSE):
            key = _PITCHES[following]  # "1. Stimme (B)"
            index += 3
        elif word in ("melody", "solo") and _number(following):
            index += 1  # "F Horn Melody 1"
        elif number:
            before = tokens[index - 1][0] if index else ""
            if numbers and before in _PITCHES and before not in _ROMAN:
                break  # A page number or tempo behind the finished label: "Trompete 1 in B 2".
            # "2. Horn 1": one of the numbers is not the part number.
            guessed = guessed or glued or not _number(word) or bool(index == 0 and numbers and number not in numbers)
            numbers.append(number)
            index += 1
        elif (word in _CONNECTORS and numbers
              and (_number(following) or following in _OCR_NUMBERS or following == _BASS_CLEF)):
            # "I u. I" names the same part twice: one of the numerals was misread.
            guessed = guessed or (_number(following) or _OCR_NUMBERS.get(following)) == numbers[-1]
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
    # Band parts rarely go beyond a 4th voice: a higher number is most likely misread.
    guessed = guessed or any(int(n) > 4 for n in numbers)
    return voice, key, guessed


Label = namedtuple("Label", "instrument voice key nested fuzzy guessed")


def find_labels(lines, target_language, mapping, ignore=frozenset()):
    """Return every Label found in the lines, skipping terms read from words in ignore."""
    return [label for label in _find_labels(lines, target_language, mapping, ignore) if label.instrument]


def _find_labels(lines, target_language, mapping, ignore):
    """Like find_labels, with a Label without instrument for each name the mapping lacks."""
    terms = _terms(mapping, target_language)
    labels = []
    for line in lines:
        if _COPYRIGHT.search(fold(line)):
            continue
        tokens = _tokens(line, terms)
        words = [text for text, _ in tokens]
        for index in range(1, len(tokens)):
            # "Flöte 1 C. Muster" names a composer, not a key.
            if tokens[index][1] and words[index] in _SHORT_PITCHES and _number(words[index - 1]):
                words[index] += "."
        depth = []
        level = 0
        for word in words:
            if word in _CLOSE and not level and depth:
                depth[-1] = 1  # OCR lost the opening parenthesis: "Direktion)".
            level += word in _OPEN
            level = max(0, level - (word in _CLOSE))
            depth.append(level)
        for start, end, instrument, fuzzy in _matches(tokens, terms):
            # "English" on every page of an "Oboe 2 / English Horn" part looks like a title word.
            if instrument and ignore & set(words[start:end]):
                continue
            parsed = _read_label(words, start, end)
            if parsed is None:
                continue
            voice, key, guessed = parsed
            # Terms such as "cor" also turn up in OCR noise: count them only with a number or key.
            if len("".join(words[start:end])) <= 3 and not (voice or key):
                continue
            # "Stimme" is an everyday word, and "2. Stimme" may follow an instrument.
            if instrument in OPEN_NAMES and not (voice and key):
                continue
            labels.append(Label(instrument, voice, key, depth[start] > 0, fuzzy, guessed))
    return labels


def read_label(lines, target_language, mapping, ignore=frozenset()):
    """Return ((instrument, voice, key), doubtful) for the lines, or None when absent or ambiguous.

    Labels in parentheses name an alternative part and count only without another label.
    A label is doubtful when part numbers were guessed from OCR errors, when several
    copies of the label disagree, as on two-up sheets, or when the part also names an
    instrument the mapping lacks. Words in ignore, such as the work title
    "Trompeten-Echo", never name the instrument.
    """
    labels = _find_labels(lines, target_language, mapping, ignore)
    # "Oboe 2 / English Horn" is more than an oboe part.
    incomplete = any(label.instrument is None and not label.nested for label in labels)
    labels = [label for label in labels if label.instrument]
    for weaker in ("nested", "fuzzy"):
        if any(not getattr(label, weaker) for label in labels):
            labels = [label for label in labels if not getattr(label, weaker)]
    for label in labels:
        if label.instrument in SCORE_NAMES:
            return (label.instrument, "", ""), False
    instruments = {label.instrument for label in labels}
    other = instruments - OPEN_NAMES
    unread = set()
    if other and other != instruments:
        # A part of a flexible edition lists the instruments it suits; next to a single one
        # it only repeats the number.
        named = [label for label in labels if (label.instrument in OPEN_NAMES) == (len(other) > 1)]
        unread = {label.voice for label in labels} - {label.voice for label in named} - {""}
        unread = unread if len(other) == 1 else set()
        labels = named
    elif instruments & _DRUM_PARTS and instruments <= UNPITCHED | {"Mallets"}:
        main = next(label.instrument for label in labels if label.instrument in _DRUM_PARTS)
        labels = [label for label in labels if label.instrument == main]
    instruments = {label.instrument for label in labels}
    if len(instruments) != 1:
        return None
    voices = {label.voice for label in labels if label.voice}
    keys = {label.key for label in labels if label.key}
    numbers = sorted({n for voice in voices for n in voice.split("+")}, key=int)
    doubtful = (any(label.guessed for label in labels) or len(voices) > 1 or len(keys) > 1
                or bool(unread) or incomplete)
    return (instruments.pop(), "+".join(numbers), keys.pop() if len(keys) == 1 else ""), doubtful


def combined_label(lines, language, mapping, ignore=frozenset()):
    """Suggest common doublings only when both instruments are explicitly joined.

    Keep the usual single-instrument parser strict. This proposal is for review,
    never for automatic confirmation of imported files.
    """
    for line in lines:
        if not re.search(r"[/+&–-]", line):
            continue
        halves = re.split(r"[/+&–-]", line)
        if len(halves) != 2:
            continue
        left, right = (find_labels([half], language, mapping, ignore) for half in halves)
        if len(left) != 1 or len(right) != 1:
            continue
        a, b = left[0], right[0]
        if a.nested or b.nested or a.fuzzy or b.fuzzy:
            continue
        pair = {a.instrument, b.instrument}
        if pair not in ({"Flöte", "Piccolo"}, {"Flute", "Piccolo"},
                        {"Tenorhorn", "Bariton"}, {"Tenorhorn", "Baritone"}):
            continue
        if (a.voice and b.voice and a.voice != b.voice) or (a.key and b.key and a.key != b.key):
            continue
        if a.instrument in {"Piccolo", "Bariton", "Baritone"}:
            a, b = b, a
        return f"{a.instrument} + {b.instrument}", a.voice or b.voice, a.key or b.key
    return None


def part_label(lines, target_language, mapping):
    """Return one (instrument, voice, key) for the lines, or None when absent or ambiguous."""
    found = read_label(lines, target_language, mapping)
    return found[0] if found else None
