"""Look for the titles of a table of contents on the pages themselves.

Reading a title without knowing it is hard on old scans, and the second piece of a file has no
title of its own in the review. A title that is known only has to be similar to some words.
"""
from difflib import SequenceMatcher

import pymupdf as fitz
import pytesseract

from core.header_lines import _text_lines, _usable
from core.piece_list import _FILLERS, _variants, _words
from core.processor import OCR_SLOTS, ocr_input, pdf_page_to_image

_DPI = 200
_MIN_LETTERS = 6  # Shorter titles turn up by chance.


def page_lines(page):
    """Text and height on the page, from 0 to 1, of every line. Uses the text layer if there is one."""
    lines = _text_lines(page, 1, lambda text: False)
    if _usable(lines):
        return [(line.text, line.y0) for line in lines]
    dpi = _DPI if max(page.rect.width, page.rect.height) < 1300 else _DPI // 2
    image = pdf_page_to_image(page, dpi).convert("L")
    with OCR_SLOTS:
        try:
            # Sparse text: a title stands anywhere between the staves.
            data = pytesseract.image_to_data(ocr_input(image), lang="deu+eng", config=f"--psm 11 --dpi {dpi}",
                                             output_type=pytesseract.Output.DICT, timeout=90)
        except (RuntimeError, OSError):
            return []
    rows = {}
    for i, text in enumerate(data["text"]):
        if text.strip():
            rows.setdefault((data["block_num"][i], data["par_num"][i], data["line_num"][i]), []).append(i)
    return [(" ".join(data["text"][i] for i in row), min(data["top"][i] for i in row) / image.height)
            for row in rows.values() if sum(float(data["conf"][i]) for i in row) / len(row) >= 50]


def _targets(title):
    for variant in _variants(title):
        words = _words(variant)
        yield "".join(words)
        # Lists often add "Marsch", but "Marsch" alone says nothing.
        rest = [word for word in words if word not in _FILLERS]
        if len(rest) >= 2:
            yield "".join(rest)


def _contains(words, target):
    needed = 0.85 if len(target) >= 8 else 0.92
    for start in range(len(words)):
        joined = ""
        for word in words[start:]:
            joined += word
            if len(joined) > len(target) * 1.3:
                break
            if SequenceMatcher(None, joined, target, autojunk=False).ratio() >= needed:
                return True
    return False


def find_titles(lines, titles):
    """Where each title stands first on the page: {index of the title: height from 0 to 1}."""
    read = sorted((height, _words(text)) for text, height in lines)
    found = {}
    for index, title in enumerate(titles):
        targets = {target for target in _targets(title) if len(target) >= _MIN_LETTERS}
        for height, words in read:
            if any(_contains(words, target) for target in targets):
                found[index] = height
                break
    return found


def search_pdf(path, preparation, titles):
    """The prepared pages, counted from 1, on which each title stands."""
    result = {}
    with fitz.open(path) as pdf:
        preparation.apply(pdf)
        for page in pdf:
            for index in find_titles(page_lines(page), titles):
                result.setdefault(index, []).append(page.number + 1)
    return result
