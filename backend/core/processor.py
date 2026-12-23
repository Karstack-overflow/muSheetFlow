import os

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
import math

Image.MAX_IMAGE_PIXELS = None


# Resolution of the finished pages.
DPI = 300


def pdf_page_to_image(page, dpi=DPI):
    zoom = dpi / 72.0
    mat = fitz.Matrix(zoom, zoom)
    pix = page.get_pixmap(matrix=mat, alpha=False)
    img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
    return img


def rotate_page(image_pil, angle):
    return image_pil.rotate(angle, expand=True, fillcolor=(255, 255, 255)) if angle else image_pil


def split_image_vertically(image_pil):
    w, h = image_pil.size
    mid = w // 2
    left = image_pil.crop((0, 0, mid, h))
    right = image_pil.crop((mid, 0, w, h))
    return [left, right]


def is_landscape(image_pil):
    w, h = image_pil.size
    return w > h


def enhance_contrast(image_pil):
    """Stretch the tones between the ink and the paper peak of the histogram."""
    img = np.array(image_pil.convert("L"))

    # 1. Build luminance histogram
    counts = np.bincount(img.ravel(), minlength=256).astype(np.int64)
    total = int(counts.sum())

    d_counts = counts / total

    padded = np.concatenate(([0, 0], d_counts, [0, 0]))
    peaks = []
    for i in range(256):
        pi = i + 2  # index in padded array
        if d_counts[i] > padded[pi - 1] and d_counts[i] > padded[pi - 2] and \
           d_counts[i] > padded[pi + 1] and d_counts[i] > padded[pi + 2]:
            p = {"value": i, "height": d_counts[i],
                 "left_bottom": d_counts[i], "right_bottom": d_counts[i],
                 "left": i, "right": i, "mass": d_counts[i]}
            # Extend left
            for j in range(i - 1, -1, -1):
                if d_counts[j] < p["left_bottom"] or (j > 0 and d_counts[j - 1] < p["left_bottom"]):
                    p["left_bottom"] = min(p["left_bottom"], d_counts[j])
                    p["left"] = j
                    p["mass"] += d_counts[j]
                else:
                    break
            # Extend right
            for j in range(i + 1, 256):
                if d_counts[j] < p["right_bottom"] or (j < 255 and d_counts[j + 1] < p["right_bottom"]):
                    p["right_bottom"] = min(p["right_bottom"], d_counts[j])
                    p["right"] = j
                    p["mass"] += d_counts[j]
                else:
                    break
            peaks.append(p)

    if not peaks:
        return image_pil
       
    def magnitude(h):
        return math.log10(1e4 * h + 1)

    def white_score(p):
        v_score = (p["value"] / 255.0) ** 3
        m_score = math.log10(100 * p["mass"]) if p["mass"] > 0.1 else 10 * p["mass"]
        return v_score * m_score

    def black_score(p):
        v_score = (1 - p["value"] / 255.0) ** 3
        h_score = magnitude(p["height"]) - magnitude(min(p["left_bottom"], p["right_bottom"]))
        return v_score * h_score

    white_peak = max(peaks, key=white_score)
    black_peak = max(peaks, key=black_score)

    if white_peak["value"] <= black_peak["value"]:
        return image_pil

    PERCENTILE = 0.2

    white_total = int(counts[white_peak["left"]:white_peak["right"] + 1].sum())
    white_cumul = 0
    white_point = white_peak["right"]
    for i in range(white_peak["left"], white_peak["right"]):
        white_cumul += counts[i]
        if white_cumul >= PERCENTILE * white_total:
            white_point = i
            break

    black_total = int(counts[:black_peak["right"] + 1].sum())
    black_cumul = 0
    black_point = black_peak["left"]
    for i in range(black_peak["right"], black_peak["left"], -1):
        black_cumul += counts[i]
        if black_cumul >= PERCENTILE * black_total:
            black_point = i
            break

    if white_point <= black_point:
        return image_pil

    GAMMA = 2.2
    MULTIPLIER = 16
    MAX_LUM = 255 * MULTIPLIER

    i_to_l = np.array([int(round(((x / 255.0) ** (1 / GAMMA)) * MAX_LUM)) for x in range(256)], dtype=np.int32)
    l_to_i = np.array([int(round(((x / MAX_LUM) ** GAMMA) * 255)) for x in range(MAX_LUM + 1)], dtype=np.uint8)

    black_l = int(i_to_l[black_point])
    white_l = int(i_to_l[white_point])
    denom = white_l - black_l
    if denom <= 0:
        return image_pil

    lut = np.zeros(256, dtype=np.uint8)
    for v in range(256):
        clamped = max(black_point, min(v, white_point))
        lum = int(i_to_l[clamped])
        stretched = (lum - black_l) * MAX_LUM // denom
        stretched = max(0, min(stretched, MAX_LUM))
        lut[v] = l_to_i[stretched]

    result = lut[img]
    return Image.fromarray(result)

def is_blank_page(image_pil, threshold=220, min_ink_pct=0.005):
    """
    Checks if a page is considered blank based on the percentage of dark pixels.
    """
    img_cv = np.array(image_pil.convert("L"))
    # Count pixels darker than the threshold
    ink_pixels = np.sum(img_cv < threshold)
    total_pixels = img_cv.size
    ink_pct = ink_pixels / total_pixels
    return ink_pct < min_ink_pct

def auto_tight_bbox(image_pil, threshold=220, pad_px=int(3 / 25.4 * DPI), min_ink_pct=0.005):
    """
    Tight bbox of ink within image_pil, padded by pad_px and clamped to bounds.
    Returns None if the image is effectively blank (same convention as is_blank_page).
    """
    img_l = np.array(image_pil.convert("L"))
    ink_mask = img_l < threshold
    if ink_mask.sum() / ink_mask.size < min_ink_pct:
        return None
    ys, xs = np.where(ink_mask)
    h, w = img_l.shape
    left = max(0, int(xs.min()) - pad_px)
    top = max(0, int(ys.min()) - pad_px)
    right = min(w, int(xs.max()) + 1 + pad_px)
    bottom = min(h, int(ys.max()) + 1 + pad_px)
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
        best_angle, expand=True, resample=Image.BICUBIC, fillcolor=(255, 255, 255)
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
    return pytesseract.image_to_string(thresh, lang="eng+deu+ita+fra", config="--psm 4")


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


def fit_to_page(image_pil, output_format, prepared_size=None):
    """Centre the image on its page, or keep its own size with "As cropped".

    "Automatic" follows the size and orientation of the prepared page, in pixels, which
    may be larger than the image when its empty margins were removed.
    """
    if output_format.casefold() == "as cropped":
        return image_pil
    paper, landscape = (210, 297), output_format == "A4 Landscape"
    if output_format == "Automatic":
        width, height = prepared_size or image_pil.size
        paper, landscape = page_format(width / DPI * 25.4, height / DPI * 25.4), width > height
    short, long = (int(side / 25.4 * DPI) for side in paper)
    page_w, page_h = (long, short) if landscape else (short, long)
    w, h = image_pil.size
    scale = min(page_w / w, page_h / h)
    size = max(1, int(w * scale)), max(1, int(h * scale))
    page = Image.new("RGB", (page_w, page_h), (255, 255, 255))
    page.paste(image_pil.resize(size, Image.Resampling.LANCZOS), ((page_w - size[0]) // 2, (page_h - size[1]) // 2))
    return page


# Part of a page, from the top, that is made searchable.
_HEADING_SHARE = 0.25


def add_heading_text(page_pdf, image_pil):
    """Make title, credits and part label searchable. OCR of the staves takes most of the
    processing time and only yields stray letters."""
    heading = image_pil.crop((0, 0, image_pil.width, int(image_pil.height * _HEADING_SHARE)))
    text = pytesseract.image_to_pdf_or_hocr(
        heading.convert("RGB"), extension="pdf", lang="eng+deu+ita", config="-c textonly_pdf=1")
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
    preparation=None,
):
    """Draw the finished pages of a PDF. Also returns its first page before any enhancement."""
    first_page = None
    with fitz.open(pdf_path) as pdf_document, fitz.open() as output_pdf:
        if preparation:
            preparation.apply(pdf_document)
        for page in pdf_document:
            sheet = rotate_page(pdf_page_to_image(page, dpi=DPI), base_rotation)
            for image in split_image_vertically(sheet) if do_split and is_landscape(sheet) else [sheet]:
                if remove_white_pages and is_blank_page(image):
                    continue
                image = crop_percent(image, crop_x, crop_y, crop_w, crop_h)
                if first_page is None:
                    first_page = image
                prepared_size = image.size
                if auto_deskew_after:
                    image = auto_deskew_cropped(image)
                if auto_tight_crop and (bbox := auto_tight_bbox(image)):
                    image = image.crop(bbox)
                image = fit_to_page(image, output_format, prepared_size)
                if auto_contrast:
                    image = enhance_contrast(image)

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
