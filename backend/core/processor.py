import os
from threading import BoundedSemaphore

# Tesseract starts one OpenMP thread per core for every call. Parallel calls then compete
# for the cores and run many times slower than with one thread each.
os.environ.setdefault("OMP_THREAD_LIMIT", "1")

from core.score_metadata import read_score_metadata, write_score_metadata
import cv2
import numpy as np
import pymupdf as fitz
from PIL import Image
import io
import pytesseract
from core.mapping import standardize_name
from core.scan_cleanup import STAINED, clean_page, is_bitonal
import math

Image.MAX_IMAGE_PIXELS = None


# Share the OCR budget across simultaneous analyses, title recognition and exports.
OCR_WORKERS = min(4, os.cpu_count() or 1)
OCR_SLOTS = BoundedSemaphore(OCR_WORKERS)


# Resolution of the finished pages.
DPI = 300


def pdf_page_to_image(page, dpi=DPI):
    zoom = dpi / 72.0
    mat = fitz.Matrix(zoom, zoom)
    pix = page.get_pixmap(matrix=mat, alpha=False)
    return Image.frombytes("RGB", (pix.width, pix.height), pix.samples_mv)


def _grayscale_rgb(image):
    pixels = np.asarray(image)
    red = pixels[..., 0]
    return np.array_equal(red, pixels[..., 1]) and np.array_equal(red, pixels[..., 2])


def without_unused_color(image_pil):
    """Keep the same pixels in a third of the data when a page has no color."""
    return image_pil.getchannel("R") if _grayscale_rgb(image_pil) else image_pil


def ocr_input(image):
    """Hand an image to Tesseract uncompressed; packing it as PNG takes longer than reading it."""
    image = Image.fromarray(image) if isinstance(image, np.ndarray) else image.copy()
    image.format = "PPM"
    return image


def rotate_page(image_pil, angle):
    return image_pil.rotate(angle, expand=True, fillcolor="white") if angle else image_pil


def split_image_vertically(image_pil):
    w, h = image_pil.size
    mid = w // 2
    left = image_pil.crop((0, 0, mid, h))
    right = image_pil.crop((mid, 0, w, h))
    return [left, right]


def is_landscape(image_pil):
    w, h = image_pil.size
    return w > h


def _tone_peaks(shares):
    """Peaks of a histogram, each with the slopes on both sides that belong to it."""
    padded = [0, 0, *shares, 0, 0]
    peaks = []
    for value, height in enumerate(shares):
        at = value + 2
        if height <= max(padded[at - 2], padded[at - 1], padded[at + 1], padded[at + 2]):
            continue
        mass = height
        edges = []
        bottoms = []
        for step, last in ((-1, 0), (1, 255)):
            edge, bottom = value, height
            while edge != last:
                tone = edge + step
                # A single higher tone does not end the slope when the one behind it is lower.
                if shares[tone] >= bottom and (tone == last or shares[tone + step] >= bottom):
                    break
                bottom = min(bottom, shares[tone])
                edge = tone
                mass += shares[tone]
            edges.append(edge)
            bottoms.append(bottom)
        peaks.append({"value": value, "height": height, "mass": mass,
                      "left": edges[0], "right": edges[1], "bottom": min(bottoms)})
    return peaks


def _white_score(peak):
    mass = peak["mass"]
    return (peak["value"] / 255) ** 3 * (math.log10(100 * mass) if mass > 0.1 else 10 * mass)


def _black_score(peak):
    rise = math.log10(1e4 * peak["height"] + 1) - math.log10(1e4 * peak["bottom"] + 1)
    return (1 - peak["value"] / 255) ** 3 * rise


def _tone_at_share(counts, tones, total, fallback, share=0.2):
    """The first of the tones by which a share of the total is reached."""
    reached = 0
    for tone in tones:
        reached += counts[tone]
        if reached >= share * total:
            return tone
    return fallback


_GAMMA = 2.2
_MAX_LUMINANCE = 255 * 16
_TO_LUMINANCE = [round((tone / 255) ** (1 / _GAMMA) * _MAX_LUMINANCE) for tone in range(256)]


def enhance_contrast(image_pil):
    """Stretch the tones between the ink and the paper peak of the histogram."""
    gray = image_pil.convert("L")
    counts = gray.histogram()
    total = sum(counts)
    peaks = _tone_peaks([count / total for count in counts])
    if not peaks:
        return image_pil
    white = max(peaks, key=_white_score)
    black = max(peaks, key=_black_score)
    if white["value"] <= black["value"]:
        return image_pil

    white_point = _tone_at_share(counts, range(white["left"], white["right"]),
                                 sum(counts[white["left"]:white["right"] + 1]), white["right"])
    black_point = _tone_at_share(counts, range(black["right"], black["left"], -1),
                                 sum(counts[:black["right"] + 1]), black["left"])
    darkest, lightest = _TO_LUMINANCE[black_point], _TO_LUMINANCE[white_point]
    if lightest <= darkest:
        return image_pil

    def stretch(tone):
        luminance = _TO_LUMINANCE[max(black_point, min(tone, white_point))]
        stretched = (luminance - darkest) * _MAX_LUMINANCE // (lightest - darkest)
        return round((stretched / _MAX_LUMINANCE) ** _GAMMA * 255)

    curve = [stretch(tone) for tone in range(256)]
    # Use one curve for all channels so coloured pencil marks remain visible.
    if image_pil.mode == "RGB" and not _grayscale_rgb(image_pil):
        return image_pil.point(curve * 3)
    return gray.point(curve)


def is_blank_page(image_pil, threshold=220, min_ink_pct=0.005):
    """
    Checks if a page is considered blank based on the percentage of dark pixels.
    """
    gray = np.asarray(image_pil.convert("L"))
    return np.count_nonzero(gray < threshold) / gray.size < min_ink_pct

def auto_tight_bbox(image_pil, threshold=220, pad_px=int(3 / 25.4 * DPI), min_ink_pct=0.005):
    """
    Tight bbox of ink within image_pil, padded by pad_px and clamped to bounds.
    Returns None if the image is effectively blank (same convention as is_blank_page).
    """
    ink = np.asarray(image_pil.convert("L")) < threshold
    if np.count_nonzero(ink) / ink.size < min_ink_pct:
        return None
    columns = np.flatnonzero(ink.any(axis=0))
    rows = np.flatnonzero(ink.any(axis=1))
    h, w = ink.shape
    left = max(0, int(columns[0]) - pad_px)
    top = max(0, int(rows[0]) - pad_px)
    right = min(w, int(columns[-1]) + 1 + pad_px)
    bottom = min(h, int(rows[-1]) + 1 + pad_px)
    return left, top, right, bottom

def auto_deskew_cropped(image_pil, max_angle=3.0):
    """
    Auto-deskew via horizontal projection variance.
    Robust für Notenseiten: bei korrekter Ausrichtung fallen die Notenlinien
    auf wenige Bildzeilen, was zu hoher Varianz in der Zeilensumme führt.
    Coarse search ±max_angle in 0.5° Schritten, dann fine in 0.1°.
    """
    img_gray = np.array(image_pil.convert("L"))
    h0, w0 = img_gray.shape

    # Downsample für die Winkelsuche (Genauigkeit reicht, ist aber 5–10x schneller)
    target_w = 800
    if w0 > target_w:
        scale = target_w / float(w0)
        small = cv2.resize(
            img_gray,
            (target_w, int(h0 * scale)),
            interpolation=cv2.INTER_AREA,
        )
    else:
        small = img_gray

    # Binarisieren: Ink = 1, Papier = 0
    _, binimg = cv2.threshold(
        small, 0, 1, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU
    )
    binimg = binimg.astype(np.uint8)

    if binimg.sum() < 50:
        return image_pil

    bh, bw = binimg.shape
    center = (bw / 2.0, bh / 2.0)

    def projection_variance(angle):
        M = cv2.getRotationMatrix2D(center, angle, 1.0)
        rotated = cv2.warpAffine(
            binimg, M, (bw, bh),
            flags=cv2.INTER_NEAREST,
            borderMode=cv2.BORDER_CONSTANT,
            borderValue=0,
        )
        proj = rotated.sum(axis=1).astype(np.float32)
        return float(proj.var())

    coarse_angles = np.arange(-max_angle, max_angle + 1e-6, 0.5)
    coarse_scores = [projection_variance(a) for a in coarse_angles]
    best_coarse = float(coarse_angles[int(np.argmax(coarse_scores))])

    fine_angles = np.arange(best_coarse - 0.5, best_coarse + 0.5 + 1e-6, 0.1)
    fine_scores = [projection_variance(a) for a in fine_angles]
    best_angle = float(fine_angles[int(np.argmax(fine_scores))])

    if abs(best_angle) < 0.15:
        return image_pil

    return image_pil.rotate(
        best_angle, expand=True, resample=Image.BICUBIC, fillcolor="white"
    )


def header_share(first_print=None):
    """Share of the page height that holds the heading: 15 %, or more when the print starts lower.

    The second sheet on a cut page often has a wide empty margin above its heading.
    """
    return 0.15 if first_print is None or first_print > 0.4 else max(0.15, first_print + 0.06)


def first_print(gray):
    """Where the print starts, as a share of the height, or None. Specks and the rest of a cut line do not count."""
    band, edge = max(1, gray.shape[0] // 100), gray.shape[1] // 25
    ink = gray[: 40 * band, edge: gray.shape[1] - edge] < 160
    printed = [ink[top: top + band].any(axis=0).mean() > 0.03 for top in range(0, ink.shape[0], band)]
    below_edge = printed.index(False) if False in printed else len(printed)
    return next((index * band / gray.shape[0] for index in range(below_edge, len(printed)) if printed[index]), None)


def read_header_ocr(image_pil):
    """OCR the heading of a page for its instrument name."""
    w, h = image_pil.size
    top_region = image_pil.crop((0, 0, w, int(h * header_share(first_print(np.array(image_pil.convert("L")))))))

    # Skalierung für schnellere OCR: Überschriften brauchen meist keine volle 300DPI Auflösung
    if top_region.width > 1200:
        ratio = 1200.0 / top_region.width
        top_region = top_region.resize(
            (1200, int(top_region.height * ratio)), Image.Resampling.BILINEAR
        )

    cv_img = np.array(top_region.convert("L"))
    _, thresh = cv2.threshold(cv_img, 150, 255, cv2.THRESH_BINARY)
    # psm 4: Assume a single column of text of variable sizes (oder 6 für uniform block).
    # Das ist extrem viel schneller als der standard (psm 3), der das ganze Bild analysiert.
    with OCR_SLOTS:
        return pytesseract.image_to_string(ocr_input(thresh), lang="eng+deu+ita+fra", config="--psm 4", timeout=60)


def extract_instrument_name_ocr(image_pil, target_language="English"):
    cleaned_text = " ".join(read_header_ocr(image_pil).split())
    return standardize_name(cleaned_text, target_language=target_language), cleaned_text


def crop_percent(image_pil, x, y, width, height):
    w, h = image_pil.size
    left = max(0, min(int(x / 100.0 * w), w - 1))
    top = max(0, min(int(y / 100.0 * h), h - 1))
    right = max(left + 1, min(int((x + width) / 100.0 * w), w))
    bottom = max(top + 1, min(int((y + height) / 100.0 * h), h))
    return image_pil.crop((left, top, right, bottom))


def page_format(width_mm, height_mm):
    """Short and long side of the paper for a prepared page: the smallest one it fits on.

    Pages up to a fifth larger than A4 or A3, such as concert format, are scaled down to it.
    Scans without a real size are often far larger than A3 and become A4.
    """
    short, long = sorted((width_mm, height_mm))
    for paper, tolerance in (((105, 148), 1.05), ((148, 210), 1.05), ((210, 297), 1.2), ((297, 420), 1.2)):
        if short <= paper[0] * tolerance and long <= paper[1] * tolerance:
            return paper
    return 210, 297


def _largest_scale(image_pil, page_w, page_h):
    """How far a centred image can grow before its print reaches the edge of the page."""
    box = auto_tight_bbox(image_pil)
    if box is None:
        return 0
    left, top, right, bottom = box
    w, h = image_pil.size
    return min(page_w / 2 / max(w / 2 - left, right - w / 2), page_h / 2 / max(h / 2 - top, bottom - h / 2))


def fit_to_page(image_pil, output_format, prepared_size=None, percent=100):
    """Centre the image on its page, or keep its own size with "As cropped".

    "Automatic" follows the size and orientation of the prepared page, "A4" and "A5" only
    its orientation. The prepared page is given in pixels and may be larger than the image when its empty margins were removed.

    percent enlarges or reduces the notes on the page as a printer does. White margins may be lost, print may not.
    """
    if output_format.casefold() == "as cropped":
        return image_pil
    paper, landscape = (210, 297), output_format in ("A4 Landscape", "A5 Landscape")
    if output_format.startswith("A5"):
        paper = (148, 210)
    if output_format in ("Automatic", "A4", "A5"):
        width, height = prepared_size or image_pil.size
        landscape = width > height
        if output_format == "Automatic":
            paper = page_format(width / DPI * 25.4, height / DPI * 25.4)
    short, long = (int(side / 25.4 * DPI) for side in paper)
    page_w, page_h = (long, short) if landscape else (short, long)
    w, h = image_pil.size
    scale = min(page_w / w, page_h / h)
    if percent > 100:
        scale = max(scale, min(scale * percent / 100, _largest_scale(image_pil, page_w, page_h)))
    else:
        scale *= percent / 100
    size = max(1, int(w * scale)), max(1, int(h * scale))
    page = Image.new(image_pil.mode, (page_w, page_h), "white")
    page.paste(image_pil.resize(size, Image.Resampling.LANCZOS), ((page_w - size[0]) // 2, (page_h - size[1]) // 2))
    return page


# Part of a page, from the top, that is made searchable.
_HEADING_SHARE = 0.25


def add_heading_text(page_pdf, image_pil):
    """Make title, credits and part label searchable. OCR of the staves takes most of the
    processing time and only yields stray letters."""
    heading = image_pil.crop((0, 0, image_pil.width, int(image_pil.height * _HEADING_SHARE)))
    with OCR_SLOTS:
        text = pytesseract.image_to_pdf_or_hocr(
            ocr_input(heading), extension="pdf", lang="eng+deu+ita", config="-c textonly_pdf=1", timeout=60)
    with fitz.open(stream=text, filetype="pdf") as text_doc:
        page_pdf.show_pdf_page(fitz.Rect(0, 0, page_pdf.rect.width, heading.height * 72 / DPI), text_doc, 0)


def process_pdf_document_pct(
    pdf_path,
    base_rotation=0,
    do_split=False,
    crop_x=0.0,
    crop_y=0.0,
    crop_w=100.0,
    crop_h=100.0,
    auto_deskew_after=True,
    auto_contrast=True,
    remove_white_pages=False,
    jpeg_quality=70,
    output_format="A4 Portrait",
    auto_tight_crop=False,
    clean_scans=False,
    page_scale=100,
    preparation=None,
    on_stained=None,
):
    """Draw the finished pages of a PDF. Also returns its first page before any enhancement.

    on_stained is called once if a cleaned page was so soiled that it should be compared with the original."""
    first_page = None
    with fitz.open(pdf_path) as pdf_document, fitz.open() as output_pdf:
        if preparation:
            preparation.apply(pdf_document)
        if (output_format.casefold() == "as cropped" and (crop_x, crop_y, crop_w, crop_h) == (0, 0, 100, 100)
                and not (base_rotation or do_split or auto_deskew_after or auto_contrast
                         or remove_white_pages or auto_tight_crop or clean_scans)):
            # The review still needs one rendered preview. Keep the actual pages and their text layers.
            first_page = pdf_page_to_image(pdf_document[0])
            return pdf_document.tobytes(garbage=3, deflate=True), first_page

        for page in pdf_document:
            sheet = without_unused_color(pdf_page_to_image(page, dpi=DPI))
            if clean_scans and is_bitonal(page):
                sheet, noise = clean_page(page, sheet.size)
                if noise >= STAINED and on_stained:
                    on_stained()
                    on_stained = None
            sheet = rotate_page(sheet, base_rotation)
            for image in split_image_vertically(sheet) if do_split and is_landscape(sheet) else [sheet]:
                if remove_white_pages and is_blank_page(image):
                    continue
                image = crop_percent(image, crop_x, crop_y, crop_w, crop_h)
                if first_page is None:
                    first_page = image.convert("RGB")
                prepared_size = image.size
                if auto_deskew_after:
                    image = auto_deskew_cropped(image)
                if auto_tight_crop and (bbox := auto_tight_bbox(image)):
                    image = image.crop(bbox)
                image = fit_to_page(image, output_format, prepared_size, page_scale)
                stretched = enhance_contrast(image) if auto_contrast else image
                # Pages whose tones are not stretched are stored as RGB, whether they use color or not.
                image = image.convert("RGB") if stretched is image else stretched

                jpeg = io.BytesIO()
                image.save(jpeg, format="JPEG", quality=jpeg_quality)
                page_pdf = output_pdf.new_page(width=image.width * 72 / DPI, height=image.height * 72 / DPI)
                page_pdf.insert_image(page_pdf.rect, stream=jpeg.getvalue())
                try:
                    add_heading_text(page_pdf, image)
                except Exception as exc:  # The page itself is complete without searchable text.
                    print(f"OCR failed on page {page.number + 1} of {pdf_path}: {exc}")

        score_metadata = read_score_metadata(pdf_document)
        if score_metadata:
            write_score_metadata(output_pdf, score_metadata)
        return output_pdf.tobytes(), first_page
