"""Remove specks from black-and-white scans and smooth the stepped edges of notes and staff lines.

Clean areas keep their shapes; only crumbs without a note, line or letter nearby are dropped. Where a stain
or a bad copy left dense noise, ink only counts as far as it is darker than its surroundings. Nothing is
drawn that was not scanned. All sizes in pixels are for 200 dpi.
"""
from threading import Lock

import cv2
import numpy as np
from PIL import Image
import pymupdf as fitz

DPI = 200
SCALE = 3  # The edges are smoothed on an enlarged page.

_ONE_PAGE = Lock()

_CRUMB = 4  # Always dropped up to this area.
_LONELY = 14  # Dropped up to this area without larger print nearby, so dots beside notes stay.
_PRINT = 60  # From this area on it is a note, line or letter.
_NEAR = 41
_STROKE = 15  # Straight ink of this length is a staff line, stem or beam.
_SHORT_STROKE = 11  # Thin stems on lightly soiled paper. Darker stains hold such strokes by chance.
STAINED = 0.1  # From this share of noise on, a page should be compared with the original.
_THRESHOLD, _RANGE = 0.20, 0.40  # Ink in noisy areas, as contrast to the surroundings.


def is_bitonal(page):
    """Whether the page is a scan without gray tones."""
    images = page.get_images()
    return bool(images) and all(image[4] == 1 for image in images)


def _components(mask):
    _, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    return labels, stats


def _percentile(image, percent, size):
    """A percentile filter for small images."""
    pad = size // 2
    windows = np.lib.stride_tricks.sliding_window_view(np.pad(image, pad, mode="reflect"), (size, size))
    rank = size * size * percent // 100
    # A few rows at a time, because every window is copied for sorting.
    return np.concatenate([np.partition(windows[row:row + 16].reshape(-1, windows.shape[1], size * size), rank)[..., rank]
                           for row in range(0, len(windows), 16)]).astype(np.float32)


def _noise(ink):
    """0 to 1: where many tiny black or white dots lie close together."""
    dots = np.zeros(ink.shape, np.float32)
    for mask in (ink, 1 - ink):
        _, stats = _components(mask)
        small = stats[:, cv2.CC_STAT_AREA] <= 8
        small[0] = False
        np.add.at(dots, (stats[small, cv2.CC_STAT_TOP], stats[small, cv2.CC_STAT_LEFT]), 1)
    noise = np.clip((cv2.GaussianBlur(dots, (0, 0), 16) - 0.0045) / 0.006, 0, 1)
    if not noise.any():
        return noise
    noise = cv2.GaussianBlur(cv2.dilate(noise, np.ones((25, 25))), (0, 0), 6)
    coarse = cv2.resize(cv2.boxFilter(ink.astype(np.float32), -1, (9, 9)), None, fx=0.25, fy=0.25,
                        interpolation=cv2.INTER_AREA)
    ground = cv2.resize(cv2.GaussianBlur(_percentile(coarse, 35, 13), (0, 0), 3), ink.shape[::-1])
    beside = cv2.dilate(noise, np.ones((121, 121))) > 0.5
    return np.maximum(noise, np.clip((ground - 0.12) / 0.1, 0, 1) * beside)


def _without_crumbs(ink):
    labels, stats = _components(ink)
    area = stats[:, cv2.CC_STAT_AREA]
    large = area > _PRINT
    large[0] = False
    near = cv2.dilate(large[labels].astype(np.uint8), np.ones((_NEAR, _NEAR), np.uint8)) > 0
    keep = area > _CRUMB
    keep[0] = False
    return (keep[labels] & ~((area <= _LONELY)[labels] & ~near)).astype(np.float32)


def _strokes(ink):
    """Staff lines, beams, stems and bar lines as scanned. A lost stem turns a half note into a whole one."""
    def runs(shape):
        return cv2.morphologyEx(ink, cv2.MORPH_OPEN, shape) & ink

    strokes = runs(np.ones((1, _STROKE), np.uint8)) | runs(np.ones((_STROKE, 1), np.uint8))
    beside = (ink & ~cv2.dilate(strokes, np.ones((3, 3), np.uint8))).astype(np.float32)
    light = (cv2.GaussianBlur(beside, (0, 0), 12) < 0.2).astype(np.uint8)
    for lean in (-1, 0, 1):
        shape = np.zeros((_SHORT_STROKE, 3), np.uint8)
        shape[:_SHORT_STROKE // 2, 1] = shape[_SHORT_STROKE // 2:, 1 + lean] = 1
        strokes |= runs(shape) & light
    return strokes


def _denoised(ink):
    soft = cv2.GaussianBlur(ink * 255, (0, 0), 0.7)
    averaged = cv2.fastNlMeansDenoising(soft, None, h=60, templateWindowSize=7, searchWindowSize=25)
    image = 0.55 * cv2.GaussianBlur(ink.astype(np.float32), (0, 0), 0.9) + 0.45 * averaged.astype(np.float32) / 255
    # Staff lines, stems and beams are no background: they must not make the notes on them paler.
    strokes = _strokes(ink)
    beside = cv2.GaussianBlur((ink & ~cv2.dilate(strokes, np.ones((3, 3), np.uint8))).astype(np.float32), (0, 0), 0.9)
    small = cv2.resize(beside, None, fx=0.25, fy=0.25, interpolation=cv2.INTER_AREA)
    ground = cv2.resize(cv2.GaussianBlur(_percentile(small, 50, 9), (0, 0), 2), ink.shape[::-1])
    contrast = np.clip((image - ground) / np.maximum(1 - ground, 0.12), 0, 1)
    return np.maximum(np.clip((contrast - _THRESHOLD) / _RANGE, 0, 1), strokes)


def _enlarged(image, blur):
    large = cv2.resize(image.astype(np.float32), None, fx=SCALE, fy=SCALE, interpolation=cv2.INTER_CUBIC)
    return cv2.GaussianBlur(large, (0, 0), blur)


def clean_page(page, size):
    """The page of a PDF, cleaned, as a gray image of the given width and height, and its share of noise."""
    pix = page.get_pixmap(dpi=DPI, colorspace=fitz.csGRAY, alpha=False)
    gray = np.frombuffer(pix.samples_mv, np.uint8).reshape(pix.height, pix.stride)[:, :pix.width]
    # One enlarged page takes several hundred megabytes, and OpenCV already uses all cores for it.
    with _ONE_PAGE:
        cleaned, stained = clean_scan(gray, size)
        return Image.fromarray(cleaned), stained


def clean_scan(gray, size):
    """The cleaned page in the given width and height, from a page in gray at 200 dpi, and its share of noise."""
    ink = (gray < 128).astype(np.uint8)
    noise = _noise(ink)
    result = np.clip((_enlarged(_without_crumbs(ink), 1.5) - 0.42) * 5 + 0.5, 0, 1)
    if noise.any():
        # Averaging is slow, so it only covers the part of the page with noise.
        rows, columns = np.flatnonzero(noise.any(axis=1)), np.flatnonzero(noise.any(axis=0))
        area = slice(max(0, rows[0] - 40), rows[-1] + 41), slice(max(0, columns[0] - 40), columns[-1] + 41)
        denoised = np.zeros_like(noise)
        denoised[area] = _denoised(ink[area])
        share = np.clip(_enlarged(noise, 1.0), 0, 1)
        result = result * (1 - share) + _enlarged(denoised, 1.4) * share
    labels, stats = _components((result > 0.3).astype(np.uint8))
    keep = stats[:, cv2.CC_STAT_AREA] > 30
    keep[0] = False
    # With their pale edges, which would stay behind as rings.
    around = np.ones((9, 9), np.uint8)
    dropped = cv2.dilate((~keep[labels] & (labels > 0)).astype(np.uint8), around) > 0
    result[dropped & (cv2.dilate(keep[labels].astype(np.uint8), around) == 0)] = 0
    result = np.clip(result, 0, 1)
    cleaned = cv2.resize(255 - (result * 255).astype(np.uint8), size, interpolation=cv2.INTER_AREA)
    return cleaned, float((noise > 0.5).mean())
