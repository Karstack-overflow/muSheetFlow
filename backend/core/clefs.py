"""Tell treble from bass clef at the start of the first staff of a part.

Low brass parts are often printed in both clefs with the same label, such as
"Bb Trombone 1" in treble and in bass clef. The clef is read from its shape: a treble
clef reaches well above and below its staff, a bass clef starts at the top line and
stays within the upper part of the staff.
"""
import cv2
import pymupdf as fitz
import numpy as np

CLEF_NAMES = {
    "Deutsch": {"treble": "Violinschlüssel", "bass": "Bassschlüssel"},
    "English": {"treble": "Treble Clef", "bass": "Bass Clef"},
}

# Unpitched percussion uses a neutral clef, which is neither of the two.
UNPITCHED = {"Schlagzeug", "Drum Set", "Percussion", "Becken", "Cymbals", "Tamburin", "Tambourine",
             "Kleine Trommel", "Snare Drum", "Grosse Trommel", "Bass Drum"}

_DPI = 150
_DARK = 160
_PALE = (190, 210, 230)
# Gaps in a broken staff line that are closed, in pixels at _DPI.
_MEND = 15


def _staves(lines, share):
    """Return the five line rows and the line spacing of each staff, top to bottom."""
    rows = np.where(lines.sum(axis=1) > share * lines.shape[1] * 255)[0]
    # A slightly skewed scan spreads one staff line over a few rows.
    centers = []
    for row in rows:
        if centers and row - centers[-1][-1] <= 3:
            centers[-1].append(row)
        else:
            centers.append([row])
    ys = [float(np.mean(center)) for center in centers]
    staves = []
    index = 0
    while index + 4 < len(ys):
        gaps = np.diff(ys[index:index + 5])
        # Far apart rows are lines of different staves, not one staff.
        if gaps.min() > 3 and gaps.max() < 1.35 * gaps.min() and gaps.max() < lines.shape[0] / 40:
            staves.append((ys[index:index + 5], float(gaps.mean())))
            index += 5
        else:
            index += 1
    return staves


def _classify(ink, lines, ys, spacing):
    # The staff starts where at least four of its lines carry a horizontal stroke for a
    # while, so text beside the staff, such as a copyright stamp, does not pass for its
    # start. Closing first mends lines that a light scan breaks into dashes, and the band
    # around each line allows for a skewed scan, whose lines lie a few pixels off their
    # position across the page at the left edge.
    run = int(2 * spacing)
    half = max(2, int(0.5 * spacing))
    bands = [(max(0, int(y) - half), int(y) + half + 1) for y in ys]
    # Only the rows of this staff matter, and the two around it that closing looks at.
    first = max(0, bands[0][0] - 2)
    closed = cv2.morphologyEx(ink[first:bands[-1][1] + 2], cv2.MORPH_CLOSE,
                              cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3)))
    strokes = cv2.morphologyEx(closed, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (run, 1)))
    count = sum((strokes[a - first:b - first].max(axis=0) > 0).astype(int) for a, b in bands)
    full = np.convolve((count >= 4).astype(int), np.ones(run, int), "valid") == run
    if not full.any():
        return None
    start = int(np.argmax(full))
    # Where the lines lie at the start of the staff: the row of each band with most ink.
    local = [a + int(np.argmax((strokes[a - first:b - first, start:start + run] > 0).sum(axis=1))) for a, b in bands]
    top, bottom = local[0], local[-1]
    clean = ink.copy()
    clean[lines > 0] = 0
    y0 = max(0, int(top - 4 * spacing))
    window = clean[y0:int(bottom + 4 * spacing), start + int(0.2 * spacing):start + int(3.2 * spacing)]
    count, labels, stats, _ = cv2.connectedComponentsWithStats((window > 0).astype(np.uint8), 8)
    # Thin strips are what is left of thick staff lines.
    residue = [stats[i][3] <= 1 or (stats[i][3] <= 0.3 * spacing and stats[i][2] >= 0.6 * window.shape[1])
               for i in range(count)]
    # The clef touches its staff; pieces cut off by removing the staff lines lie close
    # above or below it, while text such as a movement title lies further away.
    core = [i for i in range(1, count)
            if y0 + stats[i][1] <= bottom and y0 + stats[i][1] + stats[i][3] >= top and stats[i][4] > 3
            and not residue[i]]
    if not core:
        return None
    left = min(stats[i][0] for i in core)
    right = max(stats[i][0] + stats[i][2] for i in core)
    keep = np.zeros(window.shape, bool)
    for i in range(1, count):
        x, y, width, height, area = stats[i]
        near = y0 + y >= top - 2.6 * spacing and y0 + y + height <= bottom + 2.6 * spacing
        if i in core or (near and area > 3 and x < right and x + width > left and not residue[i]):
            keep |= labels == i
    rows = np.where(keep.any(axis=1))[0]
    columns = np.where(keep.any(axis=0))[0]
    above = (top - (y0 + rows.min())) / spacing
    below = ((y0 + rows.max()) - bottom) / spacing
    width = (columns.max() - columns.min() + 1) / spacing
    if above > 1.0 and below > 0.6:
        return "treble"
    # A percussion clef starts only at the second line, and a flat of the key signature
    # is narrower than a bass clef.
    if -0.6 < above < 0.7 and below < 0.9 and width > 1.5:
        return "bass"
    return None


def _first_clef(image, threshold, mend=0):
    _, ink = cv2.threshold(image, threshold, 255, cv2.THRESH_BINARY_INV)
    # Only the search for staves sees the mended lines; the clef keeps its own shape.
    mended = cv2.morphologyEx(ink, cv2.MORPH_CLOSE, np.ones((1, mend), np.uint8)) if mend else ink
    lines = cv2.morphologyEx(mended, cv2.MORPH_OPEN,
                             cv2.getStructuringElement(cv2.MORPH_RECT, (mended.shape[1] // 6, 1)))
    # The thin lines of a light scan break up into pieces.
    staves = _staves(lines, 0.25) or _staves(lines, 0.15)
    return _classify(ink, lines, *staves[0]) if staves else None


def detect_clef(page, turn=0):
    """Return "treble", "bass" or None for the first staff of a page."""
    pixmap = page.get_pixmap(dpi=_DPI, colorspace=fitz.csGRAY, annots=False)
    image = np.frombuffer(pixmap.samples, np.uint8).reshape(pixmap.height, pixmap.width)
    image = np.ascontiguousarray(np.rot90(image, turn))
    clef = _first_clef(image, _DARK)
    if clef:
        return clef
    # A pale print needs a lighter threshold, which also lets in dirt. An empty clef is
    # better than a wrong one, so every threshold has to see the same clef.
    seen = {_first_clef(image, threshold, _MEND) for threshold in _PALE}
    return seen.pop() if len(seen) == 1 else None
