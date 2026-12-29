"""Compare the pieces of a project with a table of contents: number, title, what is missing, what is extra.

The list is plain text, pasted or taken from the text layer of a PDF. Nothing is changed here; the
review shows the proposal and the user applies it.
"""
from difflib import SequenceMatcher
import re

from core.part_labels import fold

NUMBER = r"\d{1,5}[a-z]?"
_NUMBER = re.compile(rf"{NUMBER}(?:\s*[-–/]\s*{NUMBER})?", re.IGNORECASE)
_LEADING = re.compile(rf"^(?:nr\.?\s*)?(?P<number>{_NUMBER.pattern})(?:\s*[.):;\t|]\s*|\s+[-–]\s+|\s+)(?P<title>\S.*)$", re.IGNORECASE)
_TRAILING = re.compile(rf"^(?P<title>.*?[^\W\d_].*?)[\s.;,|:–-]+(?P<number>{_NUMBER.pattern})$", re.IGNORECASE)
_YEAR = re.compile(r"\b(?:19|20)\d\d$")
# Words that lists leave out or add freely.
_FILLERS = {"der", "die", "das", "den", "dem", "the", "marsch", "march", "polka", "walzer"}
_SIMILAR = 0.8


def _numbers(number):
    return [int(digits) for digits in re.findall(r"\d+", number)]


def split_number(text):
    """"02-03 - Alte Kameraden" as "2-3" and the title. Without a number the first part is empty."""
    match = _LEADING.match(text)
    if not match:
        return "", text
    number = re.sub(r"\s*[-–/]\s*", "-", match["number"]).lower()
    return re.sub(r"(?<!\d)0+(?=\d)", "", number), match["title"].strip()


def _rows(lines):
    """Number and title of every entry, as "1 Title", "Title 1" or with the number on a line of its own."""
    alone = [i for i, line in enumerate(lines) if _NUMBER.fullmatch(line)]
    if len(alone) >= 2 and len(alone) * 4 >= len(lines):
        # Headings such as "As of May 2023" stand before the first entry.
        start = next((i for i, line in enumerate(lines) if i in alone or not _YEAR.search(line)), 0)
        number_first = start == alone[0]
        rows, titles, number = [], [], None
        for line in lines[start:]:
            if not _NUMBER.fullmatch(line):
                titles.append(line)
                continue
            if number_first:
                if number is not None:
                    rows.append((number, titles))
                number, titles = line, []
            else:
                rows.append((line, titles))
                titles = []
        if number_first:
            rows.append((number, titles))
        return [(number, "\n".join(titles)) for number, titles in rows if titles]
    leading = [_LEADING.match(line) for line in lines]
    trailing = [_TRAILING.match(line) for line in lines]
    # "Polka 1   28" has two numbers. The side that carries one on most lines is the right one.
    matches = leading if sum(map(bool, leading)) >= sum(map(bool, trailing)) else trailing
    return [(match["number"], match["title"].strip(" .;,|")) for match in matches if match]


def parse_list(text):
    """Entries of the list in its order. A piece over several pages, listed once per page, is one entry."""
    lines = [line for line in (re.sub(r"[ \u00a0]+", " ", line).strip() for line in text.splitlines()) if line]
    entries = []
    for number, title in _rows(lines):
        number = re.sub(r"\s*[-–/]\s*", "-", number)
        last = entries[-1] if entries else None
        first, *_ = _numbers(number)
        if last and _core(last["title"]) == _core(title) and _numbers(last["number"])[-1] + 1 == first:
            last["number"] = f"{last['number'].split('-')[0]}-{number.split('-')[-1]}"
        else:
            entries.append({"number": number, "title": title})
    return entries


def _words(text):
    return re.findall(r"[^\W_]+", fold(text))


def _core(text):
    return "".join(_words(text))


def _forms(text):
    """The letters of a title, with and without the words that lists treat freely."""
    words = _words(text)
    return {core for core in ("".join(words), "".join(w for w in words if w not in _FILLERS)) if len(core) >= 3}


def _similarity(a, b):
    """1 for equal letters. A title contained in the other counts nearly as much if it is long enough."""
    best = 0
    for x in _forms(a):
        for y in _forms(b):
            short, long = sorted((x, y), key=len)
            matcher = SequenceMatcher(None, long, short, autojunk=False)
            best = max(best, matcher.ratio())
            if len(short) >= 6 and len(long) > len(short):
                for block in matcher.get_matching_blocks():
                    start = max(0, block.a - block.b)
                    window = SequenceMatcher(None, long[start:start + len(short)], short, autojunk=False).ratio()
                    best = max(best, 0.95 * window)
    return best


def _variants(title):
    """An entry can name several pieces: "Torgauer / Yorckscher", or one below the other in a cell."""
    parts = [part.strip(" ()") for part in re.split(r"\n|\s[/+–-]\s|[(),]", title)]
    return list(dict.fromkeys(part for part in [title.replace("\n", " / "), *parts] if len(_core(part)) >= 4))


def match_list(entries, pieces):
    """Assign pieces to entries. Each piece has filename and names, the texts it may be known by.

    Returns the entries with their pieces and the file names that are not in the list."""
    result = [{"number": entry["number"], "title": entry["title"].replace("\n", " / "), "pieces": []} for entry in entries]
    unlisted = []
    for piece in pieces:
        # The first name is the likeliest, so it wins a tie. Numbers of the scan are not part of a title.
        best = max(
            ((_similarity(re.sub(r"^\W*\d+\w?\W+|\(\d+\)$", "", name), variant), -order, -index, variant)
             for index, entry in enumerate(entries) for variant in _variants(entry["title"])
             for order, name in enumerate(piece["names"])), default=None)
        if best and best[0] >= _SIMILAR:
            result[-best[2]]["pieces"].append({"filename": piece["filename"], "title": best[3]})
        else:
            unlisted.append(piece["filename"])
    return result, unlisted
