"""Read the lines of text above the first staff of a page: from the text layer, otherwise by OCR."""
from dataclasses import dataclass, field
import re
from statistics import median

import cv2
import numpy as np
import pymupdf as fitz
import pytesseract

from core.part_labels import fold
from core.processor import OCR_SLOTS, auto_deskew_cropped, first_print, ocr_input, pdf_page_to_image

_DPI = 300
_OCR_LANGUAGES = "deu+eng+ita+fra"
# One reading sees the page in blocks, the other finds scattered text. What both agree on is reliable.
_OCR_LAYOUTS = (3, 11)
_MUSIC_FONT = re.compile(
    r"maestro|opus|bravura|petrucci|leland|emmentaler|engraver|sonata|musi[ck]|capella|jazz\s?font", re.IGNORECASE)
_SHORT_WORDS = set("a i in on of to my me no it is we am an at by the der die das du es im am zu ma mi la le el de "
                   "und and wir".split())


@dataclass(frozen=True)
class Word:
    """Coordinates are pixels or points while lines are formed, then shares of the page."""
    text: str
    x0: float
    y0: float
    x1: float
    y1: float
    confidence: float = 100.0
    joined: bool = False  # Put together from spaced letters.

    @property
    def height(self):
        return self.y1 - self.y0


@dataclass(frozen=True)
class Line:
    text: str
    x0: float
    y0: float
    x1: float
    y1: float
    size: float  # Height of the letters as a share of the page height.
    confidence: float = 100.0

    @property
    def center(self):
        return (self.x0 + self.x1) / 2


@dataclass
class HeaderText:
    source: str  # "text" or "ocr"
    readings: list[list[Line]] = field(default_factory=list)


def words_of(text):
    return re.findall(r"[^\W\d_]+", fold(text))


def readable(text):
    """Enough letters in a row; anything else is noise from notes and staff lines."""
    characters = re.sub(r"\s", "", text)
    letters = sum(c.isalpha() for c in characters)
    known = sum(c.isalnum() for c in characters)
    return (letters >= 3 and letters / known >= 0.6 and known / len(characters) >= 0.45
            and any(len(word) >= 3 for word in words_of(text)))


def word_quality(text):
    """Share of the letters in words that look like words. Pieces of notes give short scraps without a vowel."""
    words = re.findall(r"[^\W\d_]+", text)

    def plausible(word):
        folded = fold(word)
        if folded in _SHORT_WORDS:
            return True
        if len(word) < 3 or len(set(folded)) == 1 or not re.search("[aeiouyäöü]", folded):
            return False
        capitals = sum(c.isupper() for c in word[1:])
        return capitals in (0, len(word) - 1) or (len(word) > 5 and capitals == 1)

    total = sum(map(len, words))
    return sum(len(word) for word in words if plausible(word)) / total if total else 0


# --- Forming lines ------------------------------------------------------------------------

def _join(words):
    return Word("".join(w.text for w in words), min(w.x0 for w in words), min(w.y0 for w in words),
                max(w.x1 for w in words), max(w.y1 for w in words),
                sum(w.confidence for w in words) / len(words), True)


def _join_spaced(words):
    """Spaced letters ("W A L T Z") become words; wider gaps separate them."""
    words = sorted(words, key=lambda w: w.x0)
    result, i = [], 0
    while i < len(words):
        j = i
        while j < len(words) and len(words[j].text.strip(".,!?'’-…")) <= 1 and (
                j == i or words[j].x0 - words[j - 1].x1 < 2.2 * words[j].height):
            j += 1
        run = words[i:j]
        if sum(any(c.isalpha() for c in w.text) for w in run) >= 3:
            gaps = [b.x0 - a.x1 for a, b in zip(run, run[1:])]
            limit = max(1.7 * median(gaps), median(gaps) + 0.12 * median(w.height for w in run))
            part = [run[0]]
            for gap, word in zip(gaps, run[1:]):
                if gap > limit:
                    result.append(_join(part))
                    part = []
                part.append(word)
            result.append(_join(part))
            i = j
            continue
        word = words[i]
        # OCR tears words such as "LIG HT" apart; the gap is much narrower than a space.
        if (result and 0 <= word.x0 - result[-1].x1 < 0.17 * min(word.height, result[-1].height)
                and word.text[:1].isalpha() and result[-1].text[-1:].isalpha()):
            result[-1] = _join([result[-1], word])
        else:
            result.append(word)
        i += 1
    return result


def _detach_part(words, is_part):
    """"1. Trompete in B" close to a title in larger print is a line of its own."""
    def height(some):
        return median(w.height for w in some)

    for end in range(len(words) - 1, 0, -1):
        front, rest = words[:end], words[end:]
        if is_part(" ".join(w.text for w in front)) and height(rest) > 1.25 * height(front):
            return [front, rest]
    return [words]


def _segments(words, is_part):
    """Cut one printed row at wide gaps: part on the left, title in the middle, composer on the right."""
    words = _join_spaced(words)
    segments = [[words[0]]]
    for word in words[1:]:
        before = segments[-1][-1]
        wide = 3.2 if word.joined and before.joined else 1.3
        if word.x0 - before.x1 > wide * max(word.height, before.height):
            segments.append([word])
        else:
            segments[-1].append(word)
    return [piece for segment in segments for piece in _detach_part(segment, is_part)]


def _line(words, width, height):
    def scrap(word):
        length = sum(c.isalnum() for c in word.text)
        return length == 0 or word.confidence < 45 or (length <= 2 and word.confidence < 75)

    words = list(words)
    while len(words) > 1 and scrap(words[-1]):
        words.pop()
    while len(words) > 1 and scrap(words[0]):
        words.pop(0)
    heights = [w.height for w in words if len(w.text) > 1] or [w.height for w in words]
    letters = sum(len(w.text) for w in words)
    return Line(" ".join(w.text for w in words), words[0].x0 / width, min(w.y0 for w in words) / height,
                max(w.x1 for w in words) / width, max(w.y1 for w in words) / height, median(heights) / height,
                sum(w.confidence * len(w.text) for w in words) / letters)


# --- Text layer ---------------------------------------------------------------------------

def _text_words(page):
    """Words of the text layer. Their height is that of a capital letter, not of the font."""
    words = []
    turn = page.rotation_matrix  # To the visible page.
    for block in page.get_text("rawdict", flags=fitz.TEXT_PRESERVE_LIGATURES)["blocks"]:
        for line in block.get("lines", ()):
            across = line["dir"][0] * turn.a + line["dir"][1] * turn.c
            if across < 0.99:
                continue  # Runs up the margin, or the sheet is upside down.
            for span in line["spans"]:
                if _MUSIC_FONT.search(span["font"]):
                    continue
                word = []
                for char in [*span["chars"], None]:
                    if char is not None and char["c"].strip():
                        word.append(char)
                    elif word:
                        boxes = [fitz.Rect(c["bbox"]) * turn for c in word]
                        base = (fitz.Point(word[0]["origin"]) * turn).y
                        words.append(Word("".join(c["c"] for c in word), min(box.x0 for box in boxes),
                                          base - 0.7 * span["size"], max(box.x1 for box in boxes), base))
                        word = []
    return words


def _text_lines(page, limit, is_part):
    # The same baseline and a similar size make a line, even if the PDF places every letter on its own.
    rows = []
    for word in sorted(_text_words(page), key=lambda w: (w.y1, w.x0)):
        if word.height <= 0 or word.x1 <= 0 or word.x0 >= page.rect.width or word.y1 <= 0:
            continue  # Cut off by the preparation.
        for row in rows:
            if abs(row[-1].y1 - word.y1) < 0.25 * word.height and 0.8 < row[-1].height / word.height < 1.25:
                row.append(word)
                break
        else:
            rows.append([word])
    lines = [_line(segment, page.rect.width, page.rect.height) for row in rows for segment in _segments(row, is_part)]
    return [line for line in lines if line.y0 < limit]


def _usable(lines):
    text = " ".join(line.text for line in lines)
    return (sum(readable(line.text) for line in lines) >= 2 and "\ufffd" not in text
            and sum(c.isalpha() for c in text) >= 12)


# --- OCR ----------------------------------------------------------------------------------

def _first_staff(gray):
    """Top of the first staff as a share of the height: five long lines at equal distances."""
    height, width = gray.shape
    ink = (gray[:, int(width * 0.1): int(width * 0.95)] < 150).astype(np.uint8)
    strokes = cv2.morphologyEx(ink, cv2.MORPH_OPEN, np.ones((1, max(20, width // 25)), np.uint8))
    # Slightly skewed lines spread over several rows.
    share = np.convolve(strokes.mean(axis=1), np.ones(3), "same")
    rows = np.flatnonzero(share > 0.45)
    if not len(rows):
        return None
    lines = [median(group) for group in np.split(rows, np.flatnonzero(np.diff(rows) > 2) + 1)]
    for i in range(len(lines) - 4):
        gaps = np.diff(lines[i:i + 5])
        if 6 <= gaps.mean() <= height / 40 and gaps.max() - gaps.min() <= max(3, gaps.mean() * 0.3):
            return lines[i] / height
    return None


def _header_end(gray):
    staff = _first_staff(gray)
    start = first_print(gray) or 0
    if staff and staff > start + 0.02:
        return min(staff, 0.5)
    return max(0.25, min(0.5, start + 0.2))


def _ocr_lines(header, page_height, layout, is_part):
    with OCR_SLOTS:
        data = pytesseract.image_to_data(
            ocr_input(header), lang=_OCR_LANGUAGES, config=f"--psm {layout} --dpi {_DPI}",
            output_type=pytesseract.Output.DICT, timeout=60,
        )
    rows = {}
    for i, text in enumerate(data["text"]):
        text = text.strip().replace("ı", "i")  # An "i" whose dot is lost, in none of the languages.
        confidence = float(data["conf"][i])
        x, y, width, height = (data[name][i] for name in ("left", "top", "width", "height"))
        if (confidence < 0 or height > page_height * 0.09
                or not any(c.isalnum() or c in "&/+" for c in text)):
            continue
        rows.setdefault((data["block_num"][i], data["par_num"][i], data["line_num"][i]), []).append(
            Word(text, x, y, x + width, y + height, confidence))
    return [_line(segment, header.width, page_height) for row in rows.values() for segment in _segments(row, is_part)]


def _ocr(image, is_part, layouts=_OCR_LAYOUTS):
    upright = auto_deskew_cropped(image)
    end = _header_end(np.array(upright))
    header = upright.crop((0, 0, upright.width, max(60, int(upright.height * end))))
    return [_ocr_lines(header, upright.height, layout, is_part) for layout in layouts]


def _legible(readings, layouts):
    return sum(len(line.text) for reading in readings[:layouts] for line in reading
               if line.confidence > 80 and readable(line.text) and word_quality(line.text) > 0.8)


def read_header(page, is_part, quick=False):
    """Lines above the first staff. is_part tells whether a text only names an instrument and its part.

    quick reads a scan only once and as it lies."""
    dpi = _DPI if max(page.rect.width, page.rect.height) < 1300 else _DPI // 2
    image = pdf_page_to_image(page, dpi).convert("L")
    lines = _text_lines(page, _header_end(np.array(image)), is_part)
    if _usable(lines):
        return HeaderText("text", [lines])
    if quick:
        return HeaderText("ocr", _ocr(image, is_part, _OCR_LAYOUTS[:1]))
    readings = _ocr(image, is_part)
    if not _legible(readings, len(readings)):
        # Scanned sideways or upside down: the direction with the most legible text wins.
        turned = [_ocr(image.rotate(angle, expand=True), is_part) for angle in (90, 270, 180)]
        best = max(turned, key=lambda some: _legible(some, 1))
        if _legible(best, 1):
            readings = best
    return HeaderText("ocr", readings)
