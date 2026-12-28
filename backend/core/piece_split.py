"""Find and review piece boundaries on the prepared pages of a part book."""
from statistics import median

import cv2
import numpy as np
from pydantic import BaseModel, Field
import pymupdf as fitz
import pytesseract

from core.header_lines import readable, words_of
from core.pdf_preparation import crop_page
from core.processor import OCR_SLOTS
from core.project_files import split_source_marker
from core.title_search import find_titles, page_lines


class BookPage(BaseModel):
    start: bool
    # Percentage of the visible, prepared page. The lower section always starts a piece.
    cut: float | None = Field(default=None, ge=5, le=95)


class BookSplit(BaseModel):
    revision: str
    pages: list[BookPage] = Field(min_length=1)

    # Numbered books keep each prepared page intact, even with multiple headings.
    numbers: list[int] | None = None

    def groups(self, assignment):
        if self.numbers is not None:
            if (len(self.numbers) != len(self.pages) or len(set(self.numbers)) != len(self.pages)
                    or any(not 1 <= n <= 99999 for n in self.numbers)
                    or any(not p.start or p.cut is not None for p in self.pages)):
                raise ValueError("Provide one unique positive number per complete page")
            return [{"name": f"page_{i + 1:03}", "pages": [i], "assignment": assignment}
                    for i in range(len(self.pages))]
        if not self.pages[0].start:
            raise ValueError("The first page must start a piece")
        groups = []
        index = 0
        for page in self.pages:
            for start in ([page.start, True] if page.cut is not None else [page.start]):
                if start:
                    groups.append({"name": f"{len(groups) + 1:03}", "pages": [], "assignment": assignment})
                groups[-1]["pages"].append(index)
                index += 1
        if len(groups) < 2:
            raise ValueError("Keep the original PDF for a single piece")
        return groups

    def apply(self, doc, layout):
        """A second cut is relative to the prepared page. Keep coordinates in the original sheet."""
        if len(layout) != len(self.pages):
            raise ValueError("Review every prepared page")
        for index in reversed(range(len(layout))):
            if self.pages[index].cut is None:
                continue
            cut = self.pages[index].cut / 100
            sheet, (left, top, right, bottom) = layout[index]
            middle = top + cut * (bottom - top)
            doc.fullcopy_page(index, to=index)
            crop_page(doc[index], (0, 0, 1, cut))
            crop_page(doc[index + 1], (0, cut, 1, 1))
            layout[index:index + 1] = [(sheet, (left, top, right, middle)), (sheet, (left, middle, right, bottom))]


def _staff_bands(ink):
    """Group long horizontal strokes, allowing for skew and spaces between staff lines."""
    width = ink.shape[1]
    strokes = cv2.morphologyEx(ink, cv2.MORPH_OPEN, np.ones((1, 35), np.uint8))
    rows = np.flatnonzero(np.convolve(strokes.mean(axis=1), np.ones(7), "same") > 0.36)
    bands = np.split(rows, np.flatnonzero(np.diff(rows) > max(18, width // 50)) + 1)
    return [(int(b[0]), int(b[-1])) for b in bands if len(b) > 10]


def _heading(gray, lines, start, end):
    """Use embedded text where available. OCR only a narrow strip between systems."""
    # Lyrics sit immediately below the preceding staff. A fresh heading has
    # space above it and leaves room for the first notes below.
    gap = end - start

    def inside(offset):
        return 0 <= offset < gap if not start else gap * 0.12 < offset < gap * 0.65

    words = [text for y, text in lines if inside(y - start)]
    if not words and (gap < 10 or not np.any(gray[start:end] < 150)):
        return False
    if not words:
        with OCR_SLOTS:
            try:
                data = pytesseract.image_to_data(
                    gray[start:end], lang="deu+eng+ita+fra", config="--psm 6 --dpi 216",
                    output_type=pytesseract.Output.DICT, timeout=15,
                )
                words = [word for word, y in zip(data["text"], data["top"]) if inside(y)]
            except (RuntimeError, OSError):
                return False
    return any(len(word) >= 4 and word not in {"solo", "tutti", "trio", "dolce", "fine", "coda", "tempo"}
               for word in words_of(" ".join(words)))


def _cut_in_gap(ink, start, end):
    # Stay above the heading. Prefer rows with very little ink, ignoring noisy scan borders.
    gap = end - start
    low, high = start + gap // 8, start + gap * 2 // 5
    width = ink.shape[1]
    density = ink[low:high, width // 10: -width // 10].mean(axis=1)
    smooth = np.convolve(density, np.ones(5), "valid")
    penalty = np.abs(np.arange(len(smooth)) + low + 2 - (start + gap / 4)) / gap
    row = low + 2 + np.argmin(smooth + 0.5 * penalty)
    return round(float(row) * 100 / len(ink), 2)


def _listed_boundary(ink, bands, heights):
    """The boundary at a title of the list that stands on this page, or None if none begins a piece here."""
    for height in sorted(heights):
        row = height * len(ink)
        above = [index for index, (top, bottom) in enumerate(bands) if (top + bottom) / 2 < row]
        # No staff fits above a title at the top. What looks like one there is dirt or the rest of a cut page.
        if height < 0.12 or not above:
            return BookPage(start=True)
        if above[-1] + 1 < len(bands):
            cut = _cut_in_gap(ink, bands[above[-1]][1], bands[above[-1] + 1][0])
            return BookPage(start=False, cut=round(min(95, max(5, min(cut, height * 100 - 0.5))), 2))
    return None


def suggest_boundary(page, first=False, listed=()):
    """listed are the heights, from 0 to 1, at which titles of the user's list begin on the page."""
    scale = min(3, 3000 / max(page.rect.width, page.rect.height))
    pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), colorspace=fitz.csGRAY)
    gray = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width)
    ink = (gray < 150).astype(np.uint8)
    bands = _staff_bands(ink)
    known = _listed_boundary(ink, bands, listed)
    lines = []
    for x0, y0, x1, y1, word, *_ in page.get_text("words"):
        rect = fitz.Rect(x0, y0, x1, y1) * page.rotation_matrix
        if readable(word) and rect.intersects(page.rect):
            lines.append((rect.y0 * scale, word))

    # A continuation often starts directly with a staff. A generous heading area with
    # damaged print stays separate for review rather than silently losing a piece.
    top = bands[0][0] if bands else pix.height // 4
    start = first or bool(known and known.start) or bool(bands and top > pix.height * 0.045 and ink[:top].mean() > 0.008)
    if not start:
        start = _heading(gray, lines, 0, top)
    if known and known.cut:
        return BookPage(start=start, cut=known.cut)
    gaps = [(a, b) for (_, a), (b, _) in zip(bands, bands[1:])]
    if gaps:
        staff = median(b - a for a, b in bands)
        typical = median(b - a for a, b in gaps)
        for a, b in sorted(gaps, key=lambda gap: gap[1] - gap[0], reverse=True):
            if b - a < max(24, staff * 1.25, min(typical * 1.45, staff * 2)):
                break
            if a < pix.height * 0.05 or b > pix.height * 0.95:
                continue
            if _heading(gray, lines, a, b):
                return BookPage(start=start, cut=_cut_in_gap(ink, a, b))
    return BookPage(start=start)


def analyze_book(path, source, report, *, numbered=False, titles=()):
    """titles of the user's list show where a piece begins, even if its heading looks like any other text."""
    try:
        previous = BookSplit.model_validate_json(split_source_marker(path.parent, path.name).read_bytes())
        if previous.revision == source.revision and numbered == (previous.numbers is not None):
            return previous
    except (FileNotFoundError, ValueError):
        pass  # New book or an older, empty split marker.
    with fitz.open(path) as doc:
        if numbered:
            count = len(source.plan.layout(doc))
            return BookSplit(revision=source.revision, pages=[BookPage(start=True) for _ in range(count)],
                             numbers=list(range(1, count + 1)))
        source.plan.apply(doc)
        pages, seen = [], set()
        for index, page in enumerate(doc):
            report(index, len(doc))
            # Later finds of a title are lyrics or a second page.
            found = find_titles(page_lines(page), titles) if titles else {}
            listed = [height for entry, height in found.items() if entry not in seen]
            seen.update(found)
            pages.append(suggest_boundary(page, first=index == 0, listed=listed))
        return BookSplit(revision=source.revision, pages=pages)
