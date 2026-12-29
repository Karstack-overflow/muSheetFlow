"""Suggest title, composer and arranger of a piece from the heading of its first page.

Everything comes from the PDF itself: its text layer or a local OCR, and its metadata. A field stays
empty rather than guessed, and every suggestion says how sure it is and why. The reasons are codes
that the frontend translates.
"""
from collections import defaultdict
from difflib import SequenceMatcher
import re
from typing import Literal
import unicodedata

import pymupdf as fitz
from pydantic import BaseModel, Field

from core.header_lines import HeaderText, Line, read_header, readable, word_quality, words_of
from core.mapping import load_mapping
from core.part_labels import edit_distance, find_labels, fold, vocabulary
from core.pdf_preparation import Preparation
from core.score_metadata import read_score_metadata

FIELDS = ("title", "composer", "arranger")


class Suggestion(BaseModel):
    value: str = ""
    status: Literal["sure", "unsure", "empty"] = "empty"
    reasons: list[str] = Field(default_factory=list)
    alternative: str = ""  # What another reading or the PDF metadata says.


class PieceSuggestion(BaseModel):
    title: Suggestion = Field(default_factory=Suggestion)
    composer: Suggestion = Field(default_factory=Suggestion)
    arranger: Suggestion = Field(default_factory=Suggestion)


def _empty(*reasons):
    return Suggestion(reasons=list(reasons))


def _found(value, doubts, sure_reason):
    """Sure without doubts, otherwise unsure for these reasons."""
    doubts = list(doubts)
    return Suggestion(value=value, status="unsure" if doubts else "sure", reasons=doubts or [sure_reason])


# --- What is not a title ------------------------------------------------------------------

_LABEL_WORDS = set("in b bb es eb c f u und and i ii iii iv st nd rd th ist stimme part solo tief hoch bc tc "
                   "stimmen".split())
# Names of programs, scanners and files in the PDF metadata.
_SOFTWARE = re.compile(
    r"scan|untitled|unbenannt|ohne titel|unknown|microsoft|word|powerpoint|acrobat|adobe|canon|epson|brother|ricoh|"
    r"xerox|kyocera|konica|lexmark|naps2|camscanner|genius|musescore|sibelius|finale|dorico|capella|document|"
    r"dokument|printer|drucker|user|admin|\b(?:img|dsc|pdf)[-_ ]?\d*\b|"
    r"\.(?:pdf|docx?|mus|musx|sib|mscz|mscx|cap|capx|jpe?g|tiff?|png)$", re.IGNORECASE)
_PUBLISHER = re.compile(
    r"©|\(c\)|copyright|verlag|edition|\bgmbh\b|publish|\bpubl\b|rights|rechte|printed|gedruckt|www\.|http|"
    r"\.(?:de|com|ch|at|net)\b|\binc\b|\bltd\b|music co|\bisbn\b|\bismn\b|gema|suisa|bestell|\btel\b|kopie|"
    r"leihmaterial|musikhaus|musikve|eigentum|archiv\b|genehmigung|abdruck|kop(?:ie|y)|verboten|illegal|"
    r"\bcd\b|record|aufnahme|enregistr|opname|\bfax\b|^by .*\b(?:19|20)\d\d\b", re.IGNORECASE)
_TEMPO_FILLERS = {fold(word) for word in "e di a im zu con ma non nicht sehr fast ca".split()}
_TEMPO = _TEMPO_FILLERS | {fold(word) for word in """
    allegro allegretto andante andantino adagio moderato maestoso presto prestissimo vivace vivo largo larghetto
    lento grave tempo marschtempo marziale marcia swing rubato cantabile dolce legato fröhlich lebhaft langsam
    schnell mässig mäßig ruhig bewegt feierlich ritmico slowly medium bright slow moto troppo assai brio poco più
    piu molto alla breve fuoco spirito rock ballad beat rit walzertempo polkatempo gemütlich straight shuffle
    energico moderately gently brightly steady agitato semplice fließend zügig marcato solo soli tutti tacet
    espressivo giocoso sostenuto tranquillo animato flott cresc dim mf ff pp
""".split()}
_GENRES = {fold(word) for word in """
    marsch polka walzer march waltz konzertmarsch ouverture overture lied choral medley potpourri suite
    konzertwalzer strassenmarsch straßenmarsch fox foxtrott bolero tango mazurka ländler galopp hymne intermezzo
    konzertpolka slow beguine cha samba concert band blasorchester blasmusik for für fur arrangement schlager
    original
""".split()}
# Numbers, sources, dedications and difficulty.
_REMARK = re.compile(
    r"^(?:(?:seite|page|nr|no|op|opus|kat|bwv|kv)\b[ .:]*)?[\W\d]*$|^(?:aus|from|nach) (?:de[mrn]|the|einer)\b|"
    r"gewidmet|widmet\b|^widmung|dedicated|^performed|^repertoire|^aus dem repertoire|^(?:für|fur|for|pour)\b|"
    r"^\d{4,5} [A-ZÄÖÜ]|^original(?:noten|ausgabe)|^commissioned|^komponiert für|^duration|^dauer\b|"
    r"^(?:grade|grad|stufe)\b", re.IGNORECASE)
# "5ind" for "Sind", but not "80er" or "2nd".
_DIGIT_IN_WORD = re.compile(r"[^\W\d_]\d|\d(?!(?:er|st|nd|rd|th|te|ter)\b)[^\W\d_]", re.IGNORECASE)
_UNFINISHED = re.compile(r"\b(?:de[rsmn]|die|das|und|von|vom|zu[mr]?|im|am|an|in|the|of|and)$", re.IGNORECASE)
_METRONOME = re.compile(r"[♩♪=]\s*(?:ca\.?\s*)?\d{2,3}")


def is_tempo(text):
    if _METRONOME.search(text):
        return True
    # A note value is often read as a single letter: "Andante L 76".
    words = [word for word in words_of(text) if len(word) > 1]
    return bool(words) and all(word in _TEMPO for word in words) and any(word not in _TEMPO_FILLERS for word in words)


def is_genre(text):
    words = words_of(text)
    return bool(words) and all(word in _GENRES for word in words)


# --- People and their roles ---------------------------------------------------------------

_ROLE_WORDS = {
    "music": r"(?:musik|music|musique|musica|melodie|weise|m\.|komp(?:osition|onist|oniert|\.)?|"
             r"comp(?:osed|oser|osition|\.)?)",
    "text": r"(?:text|texte|worte|words|lyrics|liedtext|paroles|t\.)",
    "arrangement": r"(?:arr(?:angement|angiert|anged|angeur|anger|\.|g\.)?|bearb(?:eitung|eitet|eiter|\.)?|satz|"
                   r"instr(?:umentation|umentierung|\.)|einrichtung|eingerichtet|transcr(?:iption|ibed|\.)|"
                   r"transkription|adapt(?:ed|\.))",
}
_ROLE_WORD = "(?:" + "|".join(_ROLE_WORDS.values()) + ")"
_AND = r"\s*(?:und|u\.?|and|&|\+|/|,|et|e)\s*"
_ROLE_WORDS_ONLY = re.compile(rf"\W*{_ROLE_WORD}(?:{_AND}{_ROLE_WORD})*\W*", re.IGNORECASE)
# "Musik / Text & Arrangement:", "Arr. by", and without a colon only short forms such as "Arr. Muster".
# OCR reads "by" as "8y" or "bv".
_ROLE = re.compile(
    rf"(?<!\w)(?P<roles>{_ROLE_WORD}(?:{_AND}{_ROLE_WORD})*)(?:\s*(?::|(?:von|by|8y|bv|v\.)(?=\s|$)))"
    r"|(?<!\w)(?P<short>(?:arr|bearb|komp|comp|transcr|instr)\.(?=\s*(?-i:[A-ZÄÖÜ]))"
    r"|(?:arr|arrangement|bearbeitung)(?=\s+(?-i:[A-ZÄÖÜ])))", re.IGNORECASE)
_BY = re.compile(r"^\s*(?:von|by)\s+", re.IGNORECASE)
_YEARS = re.compile(r"[(\[]?\s*(?:\*\s*)?\b1[4-9]\d\d|[(\[]?\s*(?:\*\s*)?\b20\d\d")
_NAME_PARTICLES = set("van von de der den di da du la le zu und and ten del jun sen jr sr".split())
_GENRE_BY = re.compile(r"\b(?:marsch|polka|walzer|march|waltz)\s+(?:von\b|by\b|v\.)", re.IGNORECASE)
_TITLE_BY = re.compile(r"^(?P<title>.*?)[ ,]*\b(?:marsch|polka|walzer|march|waltz)?\s*(?:\b(?:von|by)\s+|\bv\.\s*)"
                       r"(?P<name>.+)$", re.IGNORECASE)


def _clean_name(text):
    text = _YEARS.split(text)[0]
    text = re.sub(r"^\W*(?:by|von)\b\W*", "", text, flags=re.IGNORECASE)
    if _ROLE_WORDS_ONLY.fullmatch(text) or text.count("(") != text.count(")"):
        return ""
    text = re.sub(r"\s+", " ", text).strip(" ,;:/-–—|_*'\"“”„«»()[]")
    text = re.sub(r"(?<=[a-zäöü]{3})!$", "l", text)  # "Runde!" for "Rundel"
    return re.sub(r"\s+\.$|(?<=[a-zäöüß]{4})\.$", "", text)


def split_roles(text):
    """"J. Muster, Arr.: K. Beispiel" as the text before the first role and pairs of roles and name."""
    matches = list(_ROLE.finditer(text))
    if not matches:
        return text, []
    pairs = []
    for match, after in zip(matches, [*matches[1:], None]):
        words = re.split(_AND + f"(?={_ROLE_WORD})", match["roles"] or match["short"], flags=re.IGNORECASE)
        roles = {role for role, pattern in _ROLE_WORDS.items()
                 if any(re.fullmatch(pattern, word.strip(), re.IGNORECASE) for word in words)}
        name = text[match.end():after.start() if after else len(text)]
        pairs.append((roles, _clean_name(_BY.sub("", name))))
    return text[:matches[0].start()].strip(" ,;/-–(["), pairs


# --- Comparing readings -------------------------------------------------------------------

def _core(text):
    return "".join(re.findall(r"\w", fold(text)))


def _same(a, b):
    return bool(_core(a)) and _core(a) == _core(b)


def _accents(text):
    return [c for c in text.casefold() if c.isalpha() and unicodedata.decomposition(c)]


def _similarity(a, b):
    a, b = _core(a), _core(b)
    return SequenceMatcher(None, a, b).ratio() if a and b else 0


def _agree(a, b):
    """What two OCR readings agree on. One alone is never sure. None if they contradict each other."""
    if not a.value or not b.value:
        only = a if a.value else b
        if not only.value:
            return a
        if "off_center" in only.reasons and ("hard_to_read" in only.reasons or len(only.value) < 6):
            return _empty("one_reading")
        return Suggestion(value=only.value, status="unsure", reasons=["one_reading"])
    if _same(a.value, b.value):
        better = max((a, b), key=lambda s: word_quality(s.value) - s.value.count(" ") / 100)
        if _accents(a.value) != _accents(b.value):  # OCR rather loses the dots of "Müller" than it invents them.
            plain, accented = sorted((a, b), key=lambda s: len(_accents(s.value)))
            return Suggestion(value=accented.value, status="unsure", reasons=["readings_differ"], alternative=plain.value)
        surer = a if a.status == "sure" else b
        return Suggestion(value=better.value, status=surer.status, reasons=surer.reasons)
    return None


def _clean_title(text):
    text = re.sub(r"[™®©]", "", text).strip(" .,;:-–|_*„“”\"'")
    text = re.sub(r"^(?:nr|no)\.?\s*\d+\s*[.:]?\s+", "", text, flags=re.IGNORECASE)
    return text.rstrip(" )") if ")" in text and "(" not in text and "{" not in text else text


def _is_debris(text):
    """Leftovers of notes and stamps beside a title: digits and single letters, no words."""
    return bool(re.search(r"\d|(?<!\w)[^\W\d_](?!\w)", text))


class _Reader:
    """Decides on the lines of one heading, with the instrument names of the saved mapping."""

    # A line below this score does not stand out: neither large nor central nor legible enough.
    _MIN_SCORE = 0.0052

    def __init__(self, mapping):
        self.mapping = mapping
        self.instruments = vocabulary(mapping) | {"euph", "baritontuba"}
        self.long_instruments = [name for name in self.instruments if len(name) >= 6]

    def is_part(self, text):
        """Only instrument, number and key, no further word as in "Trompeten-Echo"."""
        words = [word for word in words_of(text) if len(word) > 2 or word in self.instruments]
        others = [word for word in words if word not in self.instruments and word not in _LABEL_WORDS]
        if not words:
            return False
        if len(words) == len(others) == 1:  # "phonium" for "Euphonium", "Barone" for "Baritone"
            word = others[0]
            return len(word) >= 6 and (
                any(word in name for name in self.instruments)
                or any(edit_distance(word, name, 2) <= (2 if len(word) > 7 or name == "baritone" else 1)
                       for name in self.long_instruments))
        return not others and (any(word in self.instruments for word in words) or self._names_part(text))

    def _names_part(self, text):
        return bool(find_labels([text], "Deutsch", self.mapping))

    def is_name(self, text):
        """First and last name, also with initials. A single word is not enough."""
        words = re.findall(r"[^\W\d_]+(?:['’\-][^\W\d_]+)*\.?", text)
        if not 2 <= len(words) <= 7 or re.search(r"[\d=:!?()]|&\s*$", text):
            return False
        capitalized = [word for word in words if word[0].isupper()]
        if any(not word[0].isupper() and fold(word).strip(".") not in _NAME_PARTICLES for word in words):
            return False
        return (len(capitalized) >= 2 and any(len(word.strip(".")) >= 3 for word in capitalized)
                and not self.is_part(text) and not is_tempo(text) and not _PUBLISHER.search(text)
                and not any(word in _GENRES for word in words_of(text))
                # "Posaune, Bariton, Tuba" lists who plays. One such word can be a surname.
                and sum(word in self.instruments for word in words_of(text)) < 2
                and word_quality(re.sub(r"\b[^\W\d_]{1,4}\.", "", text)) >= 0.6)

    def split_title(self, text):
        """"Waldgruss, Marsch von W. Muster" gives title and composer, "Von Tal zu Tal" does not."""
        match = _TITLE_BY.match(text)
        if match and _GENRE_BY.search(text) and self.is_name(name := _clean_name(match["name"])):
            return match["title"].strip(" ,-–"), name
        return None

    # --- Title ---

    def title_lines(self, lines):
        candidates = []
        for line in lines:
            parts = self.split_title(line.text)
            text = _clean_title(split_roles(parts[0] if parts else line.text)[0])
            if (line.confidence < 60 or not readable(text) or self.is_part(text) or is_tempo(text)
                    or _PUBLISHER.search(text) or _REMARK.search(text) or word_quality(text) < 0.6):
                continue
            candidates.append((line, text))
        return candidates

    def _score(self, line, text):
        """Size counts most, then the center and legibility. Scraps of notes are often large, but short
        and at the margin."""
        letters = sum(c.isalpha() for c in text)
        aside = max(0, abs(line.center - 0.5) - 0.1)
        name = 0.5 if line.center > 0.7 and self.is_name(text) else 1
        remark = 0.7 if text[:1].islower() else 1
        return (remark * name * line.size * (1 - 1.1 * aside) * (line.confidence / 100) ** 2 * word_quality(text)
                * min(1, 0.4 + letters / 20))

    def _whole_title(self, best, text, others):
        """The best line together with parts of the same title: beside it after a wide gap, or below it."""
        lines, texts = [best], [text]
        # A number before the title may be left out, but not a name or role after it.
        shortened = text != best.text
        if shortened and not best.text.rstrip(" .,;:-–|_*“”\"'").endswith(text):
            return lines, texts
        for line, other in [] if shortened else sorted(others, key=lambda c: abs(c[0].center - best.center)):
            gap = max(line.x0 - max(k.x1 for k in lines), min(k.x0 for k in lines) - line.x1)
            if (other == line.text and abs(line.y1 - best.y1) < 0.3 * best.size
                    and 0.85 < line.size / best.size < 1.18 and gap < 0.08):
                position = len(lines) if line.x0 > best.x0 else 0
                lines.insert(position, line)
                texts.insert(position, other)
        if len(lines) > 1:
            return lines, texts
        for line, other in sorted(others, key=lambda c: c[0].y0):
            last = lines[-1]
            if (other == line.text and text.isupper() == other.isupper() and 0.9 <= line.size / best.size <= 1.12
                    and line.y0 > last.y0 and line.y0 - last.y1 < 1.1 * best.size
                    and abs(line.center - best.center) < 0.08 and "," not in other and not self.is_name(other)):
                lines.append(line)
                texts.append(other)
        return lines, texts

    def title(self, lines):
        """The suggested title and the lines it was read from."""
        candidates = self.title_lines(lines)
        ranked = sorted((c for c in candidates if not is_genre(c[1])), key=lambda c: -self._score(*c))
        if not ranked:
            return _empty("only_genre" if candidates else "no_line"), []
        # Two lines of one title are often equally strong; it starts with the upper one.
        top = self._score(*ranked[0])
        ranked.sort(key=lambda c: (self._score(*c) < 0.99 * top, c[0].y0 if self._score(*c) >= 0.99 * top else 0))
        best, first = ranked[0]
        if len(ranked) == 1 and best.center > 0.6 and self.is_name(first):
            return _empty("only_name"), []
        others = ranked[1:]
        if _UNFINISHED.search(first):  # The next line belongs to it, even if "Großen" looks like the name of a part.
            known = [line for line, _ in ranked]
            others = others + [(line, line.text) for line in lines if line not in known]
        used, texts = self._whole_title(best, first, others)
        if self._score(best, first) < self._MIN_SCORE:
            return _empty("nothing_stands_out"), used
        text = re.sub(r"\s+", " ", " ".join(texts))
        second = next((c for c in ranked[1:] if c[0] not in used), None)
        doubts = [reason for reason, applies in (
            ("hard_to_read", min(line.confidence for line in used) < 85 or word_quality(text) < 0.85
             or _DIGIT_IN_WORD.search(text)),
            ("other_line", second and self._score(*second) > 0.75 * self._score(best, first)),
            ("off_center", len(used) == 1 and abs(best.center - 0.5) > 0.22),
            ("several_lines", len(used) > 1),
            ("names_instrument", self._names_part(text)),
        ) if applies]
        return _found(text, doubts, "largest_line"), used

    # --- Composer and arranger ---

    def people(self, lines, title_lines):
        """The suggested composer and arranger, given the lines of the title."""
        named, plain = self._stated_names(sorted(lines, key=lambda line: (line.y0, line.x0)), title_lines)
        composer = self._stated(named["music"])
        if composer is None:
            composer = self._composer_by_position(plain, min((line.y0 for line in title_lines), default=0))
        return composer, self._stated(named["arrangement"]) or _empty("nothing_found")

    def _stated_names(self, lines, title_lines):
        """Names by role, and what is left of the lines without one."""
        named, plain, used = defaultdict(list), [], set()
        for i, line in enumerate(lines):
            if parts := self.split_title(line.text):
                named["music"].append((parts[1], line.confidence))
                continue
            rest, pairs = split_roles(line.text)
            is_title = line in title_lines
            if i in used or (not pairs and (is_title or _PUBLISHER.search(line.text))):
                continue
            for roles, name in pairs:
                if not name:  # "Musik von" stands alone, with the name in the line below.
                    j, name = self._name_below(lines, i, title_lines)
                    used.add(j)
                for role in roles if name else ():
                    named[role].append((name, line.confidence))
            if rest and not is_title:
                plain.append(Line(rest, line.x0, line.y0, line.x1, line.y1, line.size, line.confidence))
        return named, plain

    @staticmethod
    def _name_below(lines, i, title_lines):
        line = lines[i]
        for j, below in enumerate(lines[i + 1:], i + 1):
            if (0 < below.y0 - line.y0 < 3 * max(line.size, below.size) + line.size
                    and min(line.x1, below.x1) > max(line.x0, below.x0)
                    and below not in title_lines and not split_roles(below.text)[1]):
                return j, _clean_name(below.text)
        return None, ""

    def _stated(self, found):
        names = {}
        for name, confidence in found:
            names.setdefault(_core(name), (name, confidence))
        if not names:
            return None
        text = " / ".join(name for name, _ in names.values())
        confidence = min(confidence for _, confidence in names.values())
        if confidence < 55 or not readable(text):
            return _empty("too_hard_to_read")
        return _found(text, [reason for reason, applies in (
            ("hard_to_read", confidence < 80),
            ("several_names", len(names) > 1),
            ("not_a_full_name", not all(self.is_name(name) for name, _ in names.values())),
        ) if applies], "stated")

    def _composer_by_position(self, lines, title_top):
        for line in lines:
            name = _clean_name(line.text)
            if (_BY.match(line.text) and self.is_name(name) and line.confidence >= 55
                    and not _PUBLISHER.search(line.text)):
                return _found(name, ["hard_to_read"] if line.confidence < 80 else [], "after_by")
        right = [line for line in lines if line.center > 0.6 and line.x1 > 0.72 and line.y0 >= title_top - 0.02
                 and self.is_name(_clean_name(line.text))]
        if not right:
            return _empty("nothing_found")
        line = min(right, key=lambda line: line.y0)
        if line.confidence < 65:
            return _empty("too_hard_to_read")
        name = _clean_name(line.text)
        if _YEARS.search(line.text) and line.confidence >= 80 and len(right) == 1:
            return _found(name, [], "right_with_years")
        return _found(name, ["several_names" if len(right) > 1 else "only_position"], "")

    # --- Everything together ---

    def decide(self, header: HeaderText, metadata, filename=""):
        decisions = []
        for lines in header.readings:
            title, title_lines = self.title(lines)
            composer, arranger = self.people(lines, title_lines)
            decisions.append(({"title": title, "composer": composer, "arranger": arranger}, title_lines))
        if len(decisions) == 1:
            result = decisions[0][0]
        else:
            result = {name: self._merge(name, decisions) for name in FIELDS}
        lines = [line for reading in header.readings for line in reading]
        self._add_metadata(result, metadata, filename, lines)

        composer = result["composer"]
        # The name at the top right is not the composer if it is printed as the arranger.
        both = any({"music", "arrangement"} <= roles for line in lines for roles, _ in split_roles(line.text)[1])
        if (composer.status == "unsure" and not both
                and _similarity(composer.value, result["arranger"].value) > 0.85):
            result["composer"] = _empty("is_arranger")
        if _same(composer.value, result["title"].value):
            result["composer"] = _empty("nothing_found")
        return PieceSuggestion(**result)

    def _merge(self, name, decisions):
        pair = [decision[name] for decision, _ in decisions]
        agreed = _agree(*pair)
        if agreed is not None:
            return agreed

        def rank(i):
            contains = "".join(words_of(pair[1 - i].value)) in "".join(words_of(pair[i].value))
            if name == "title":  # The whole title instead of a part of it.
                return contains, max((self._score(line, line.text) for line in decisions[i][1]), default=0)
            return pair[i].status == "sure", contains, word_quality(pair[i].value)

        better = max((0, 1), key=rank)
        return Suggestion(value=pair[better].value, status="unsure", reasons=["readings_differ"],
                          alternative=pair[1 - better].value)

    def _without_part(self, text):
        """The metadata title "Sternenflug Bariton" names the part at its end."""
        words = text.split()
        for i in range(1, len(words)):
            if self.is_part(" ".join(words[i:])) and fold(words[i - 1]) not in {"fur", "for", "pour", "per"}:
                return " ".join(words[:i]).strip(" -–_,")
        return text

    def _add_metadata(self, result, metadata, filename, lines):
        """PDF metadata helps to find the right line. Alone it is never sure, and a name alone does not count,
        because many programs enter the owner of the computer as the author."""
        printed = _core(" ".join(line.text for line in lines))
        for name in FIELDS:
            value = re.sub(r"\s+", " ", metadata.get(name, "")).strip()
            if (not value or "_" in value or _SOFTWARE.search(value) or not readable(value)
                    or self.is_part(value)):
                continue
            if name == "title":
                value = self._without_part(value)
            before = result[name]
            core = _core(value)
            confirmed = len(core) >= 4 and core in printed
            if _same(value, before.value):
                result[name] = Suggestion(value=before.value, status="sure", reasons=["metadata_agrees"])
            elif name != "title":
                if confirmed and not before.value and self.is_name(value):
                    result[name] = Suggestion(value=value, status="unsure", reasons=["metadata_on_page"])
            elif confirmed:
                if core in _core(before.value):
                    # The page says more than the metadata, unless the rest is no text.
                    rest = _core(before.value).replace(core, " ", 1)
                    if _is_debris(rest):
                        result[name] = Suggestion(value=before.value, status="unsure", reasons=["metadata_on_page"],
                                                  alternative=value)
                    continue
                whole = [(line.confidence, text) for line, text in self.title_lines(lines) if core in _core(text)]
                found = max(whole)[1] if whole else value
                differs = not _same(found, value)  # The line holds more, perhaps misread.
                result[name] = Suggestion(value=found, reasons=["metadata_on_page"],
                                          status="unsure" if before.status == "sure" or differs else "sure",
                                          alternative=value if differs else before.value)
            elif max((_similarity(value, line.text) for line in lines), default=0) > 0.8:
                result[name] = Suggestion(value=value, status="unsure", reasons=["metadata_similar"],
                                          alternative=before.value)
            elif before.value:
                result[name] = Suggestion(value=before.value, status="unsure", reasons=["metadata_differs"],
                                          alternative=value)
            elif not _same(value, filename):
                result[name] = Suggestion(value=value, status="unsure", reasons=["metadata_only"])


def title_reader():
    """Reads the title at the top of a page in one pass, as a label for lists. It is not checked further."""
    reader = _Reader(load_mapping())

    def read(page):
        header = read_header(page, reader.is_part, quick=True)
        return reader.title(header.readings[0])[0].value[:200]

    return read


def suggest_piece(path, preparation=None):
    """Read title, composer and arranger from the first page as it is prepared. The PDF is not changed."""
    reader = _Reader(load_mapping())
    with fitz.open(path) as document:
        metadata = read_score_metadata(document)
        document.select([0])
        plan = preparation or Preparation()
        # The first page uses its own rule, if it has one.
        Preparation(standard=plan.exceptions.get(0, plan.standard)).apply(document)
        header = read_header(document[0], reader.is_part)
    return reader.decide(header, metadata, path.stem)
