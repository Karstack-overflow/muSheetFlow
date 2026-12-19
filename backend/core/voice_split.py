import base64
import io
import os
import re
import unicodedata
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256

import fitz
import numpy as np
import pytesseract
from PIL import Image

from core.mapping import load_mapping
from core.part_labels import SCORE_NAMES, edit_distance, fold, read_label, vocabulary
from core.processor import pdf_page_to_image
from core.score_metadata import read_score_metadata, write_score_metadata
from core.voice_assignments import save_confirmed_assignment


def _format_group_name(instrument: str, voice: str, key: str) -> str:
    parts = [instrument or "Unknown"]
    if voice:
        parts.append(str(voice))
    if key:
        parts.append(str(key))
    return " ".join(parts)


def _make_thumbnail_b64(image_pil, max_width: int = 480, quality: int = 75) -> str:
    img = image_pil
    if img.mode != "RGB":
        img = img.convert("RGB")
    w, h = img.size
    if w > max_width:
        ratio = max_width / float(w)
        img = img.resize((max_width, int(h * ratio)))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=quality)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


_PAGE_NUMBER = re.compile(
    r"(?:page|seite|pagina|p\.)\s*(\d{1,3})(?:\s*(?:/|of|von|sur|di)\s*(\d{1,3}))?"
    r"|([1-9]\d{0,2})\s*/\s*(\d{1,3})",
    re.IGNORECASE,
)
_PAGE_ROLES = {
    "cover": {"cover", "cover page", "deckblatt", "titelseite", "copertina", "page de titre"},
    "instrument_list": {"instrument list", "instrumentation", "instrumentenverzeichnis",
                        "strumentazione", "liste des instruments"},
    "advertisement": {"advertisement", "werbung", "publicité", "pubblicità"},
}
_UNKNOWN = ("Unknown_Instrument", "", "")
# Header words of four or more letters; shorter OCR fragments are treated as noise.
_HEADER_WORD = re.compile(r"[^\W\d_]{4,}")
# Performance directions that often sit above the first system of a continuation page.
_DIRECTIONS = set("""
    tempo allegro allegretto andante andantino adagio largo larghetto lento moderato presto
    vivace maestoso grave ritard ritardando ritenuto rall rallentando accel accelerando
    cresc crescendo decresc decrescendo diminuendo poco molto meno mosso assai sempre
    subito solo soli tutti unis fine coda segno dolce espr espressivo marcato legato
    staccato sostenuto cantabile rubato tacet attacca opt optional
""".split())
_PAGE_WORDS = {"page", "seite", "pagina", "seiten", "pages"}
# Margins searched for the part label: the heading, and the footer that some publishers
# repeat on every page of a part.
_HEADER_SHARE = 0.15
_FOOTER_SHARE = 0.08
_OCR_DPI = 300
_OCR_WORKERS = min(4, os.cpu_count() or 1)
# Phone scans of one set differ by a few percent in size.
_FORMAT_TOLERANCE = 0.06


def _pagination(text):
    numbers = set()
    totals = set()
    for line in text.splitlines():
        match = _PAGE_NUMBER.fullmatch(line.strip())
        if match:
            number, total, bare_number, bare_total = match.groups()
            numbers.add(int(number or bare_number))
            if total or bare_total:
                totals.add(int(total or bare_total))
    if len(numbers) != 1 or len(totals) > 1:
        return None, None
    number = numbers.pop()
    total = totals.pop() if totals else None
    return (None, None) if total is not None and number > total else (number, total)


def _header_identity(text, target_language, mapping):
    """Return (kind, identity, doubtful) for the text of one margin."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    for kind, headings in _PAGE_ROLES.items():
        if any(line.casefold().strip(" :.") in headings for line in lines[:2]):
            return kind, _UNKNOWN, False
    found = read_label(lines, target_language, mapping)
    if found:
        identity, doubtful = found
        return ("score" if identity[0] in SCORE_NAMES else "part"), identity, doubtful
    return "unknown", _UNKNOWN, False


def _readable(text):
    """Some notation programs embed fonts without a usable text layer: only control codes."""
    characters = [c for c in text if not c.isspace()]
    unreadable = sum(c == "\ufffd" or unicodedata.category(c) in ("Cc", "Co", "Cn", "Cs")
                     for c in characters)
    return unreadable <= 0.1 * len(characters)


def _margin_text(page, top, bottom):
    # Text coordinates are unrotated, while the header is relative to the visible page.
    rect = page.rect
    return page.get_text(
        clip=fitz.Rect(0, rect.height * top, rect.width, rect.height * bottom)
        * page.derotation_matrix,
        sort=True,
    )


def _ocr_margin(image):
    """OCR one margin strip. Sparse-text mode also finds a label between title, tempo and composer."""
    return pytesseract.image_to_string(image, lang="eng+deu+ita+fra", config="--psm 11")


def _read_scan(header_image, footer_image, target_language, mapping):
    # Read the footer only when the heading has no label, so each page usually costs one OCR run.
    header = _ocr_margin(header_image)
    footer = ""
    if footer_image is not None and _header_identity(header, target_language, mapping)[0] == "unknown":
        footer = _ocr_margin(footer_image)
    return header, footer


def _render_scan(page):
    pixmap = page.get_pixmap(dpi=_OCR_DPI, colorspace=fitz.csGRAY, annots=False)
    image = np.frombuffer(pixmap.samples, np.uint8).reshape(pixmap.height, pixmap.width)
    blank = np.count_nonzero(image < 220) < 0.005 * image.size
    header = np.ascontiguousarray(image[: int(image.shape[0] * _HEADER_SHARE)])
    footer = np.ascontiguousarray(image[int(image.shape[0] * (1 - _FOOTER_SHARE)):])
    return header, None if blank else footer, blank, Image.fromarray(image)


def _page_evidence(doc, target_language, mapping, want_thumbnail):
    """Read header and footer of every page; scanned margins are OCRed in parallel."""
    pages = []
    with ThreadPoolExecutor(max_workers=_OCR_WORKERS) as pool:
        for page in doc:
            header = _margin_text(page, 0, _HEADER_SHARE)
            footer = _margin_text(page, 1 - _FOOTER_SHARE, 1)
            if not _readable(header + footer):
                header = footer = ""
            evidence = {"header": header, "footer": footer, "blank": False, "scan": None,
                        "size": (page.rect.width, page.rect.height), "thumbnail": None}
            kind = _header_identity(header, target_language, mapping)[0]
            image = None
            if kind == "unknown" and (not header.strip() or page.get_images()):
                header_image, footer_image, evidence["blank"], image = _render_scan(page)
                evidence["scan"] = pool.submit(
                    _read_scan, header_image, footer_image, target_language, mapping
                )
            if want_thumbnail:
                if image is None:
                    image = pdf_page_to_image(page, dpi=100)
                evidence["thumbnail"] = _make_thumbnail_b64(image)
            pages.append(evidence)
    for evidence in pages:
        if evidence["scan"] is not None:
            header, footer = evidence["scan"].result()
            evidence["header"] = header or evidence["header"]
            evidence["footer"] = footer + "\n" + evidence["footer"]
        _classify(evidence, target_language, mapping)
    return pages


def _classify(evidence, target_language, mapping):
    header, footer = evidence["header"], evidence["footer"]
    kind, identity, doubtful = _header_identity(header, target_language, mapping)
    source = "header"
    if kind == "unknown" and not evidence["blank"]:
        footer_kind, footer_identity, footer_doubtful = _header_identity(footer, target_language, mapping)
        if footer_kind in ("part", "score"):
            kind, identity, doubtful, source = footer_kind, footer_identity, footer_doubtful, "footer"
    if kind == "unknown":
        source = None
    number, total = _pagination(header + "\n" + footer)
    words = {fold(word) for word in _HEADER_WORD.findall(header)}
    evidence.update(
        kind=kind, identity=identity, doubtful=doubtful, source=source,
        number=number, total=total, words=words,
        number_only=all(
            _PAGE_NUMBER.fullmatch(line.strip()) for line in header.splitlines() if line.strip()
        ),
        # A page without header words, apart from performance directions, may continue a part.
        bare=kind == "unknown" and number is None and words <= _DIRECTIONS and not evidence["blank"],
        raw_text=" ".join((header + (" " + footer if source == "footer" else "")).split()),
    )


def _title_words(pages, metadata_title, mapping):
    """Words of the work title, composer or arranger that head the first page of each part.

    They are header words that recur on many pages and are neither instrument names,
    performance directions nor page labels.
    """
    ignored = vocabulary(mapping) | _DIRECTIONS | _PAGE_WORDS
    counts = Counter(word for page in pages for word in page["words"] - ignored)
    titled = {fold(word) for word in _HEADER_WORD.findall(metadata_title or "")} - ignored
    words = {word for word in titled if counts[word] >= 2}
    if counts:
        most = max(counts.values())
        if most >= max(2, 0.2 * len(pages)):
            words |= {word for word, count in counts.items() if count >= 0.6 * most}
    return words


def _starts_part(words, title_words):
    return any(
        word in title_words
        or (len(word) >= 6 and any(edit_distance(word, title, 1) <= 1 for title in title_words))
        for word in words
    )


def _similar_format(size, other):
    if size is None or other is None or (size[0] > size[1]) != (other[0] > other[1]):
        return False
    return all(abs(a - b) <= _FORMAT_TOLERANCE * max(a, b) for a, b in zip(size, other))


def _compatible(identity, group):
    instrument, voice, key = identity
    if instrument != group["instrument"]:
        return False
    if key and group["key"] and key != group["key"]:
        return False
    # OCR often confuses I and II in combined parts such as "I & III".
    return not (voice and group["voice"]
                and not set(voice.split("+")) & set(group["voice"].split("+")))


def _page_fingerprint(page):
    pixmap = page.get_pixmap(dpi=72, colorspace=fitz.csGRAY, annots=False)
    return (pixmap.width, pixmap.height, sha256(pixmap.samples).digest())


def _label(group):
    return group["instrument"], group["voice"], group["key"]


def _duplicate_candidates(doc, groups):
    labels = Counter((g["instrument"], g["voice"], g["key"]) for g in groups if g["kind"] == "part")
    seen = {}
    candidates = []
    for index, group in enumerate(groups):
        label = (group["instrument"], group["voice"], group["key"])
        if group["kind"] != "part" or labels[label] < 2:
            continue
        fingerprints = tuple(
            _page_fingerprint(doc[p])
            for p in group["pages"]
        )
        signature = (label, fingerprints)
        if signature in seen:
            candidates.append({"groups": [seen[signature], index], "reason": "identical_rendering"})
        else:
            seen[signature] = index
    return candidates


def analyze_pdf_voices(
    pdf_path: str,
    target_language: str = "Deutsch",
    include_thumbnails: bool = True,
) -> dict:
    """Group the pages of a set into parts and flag ambiguous pages.

    A page continues the previous part when it carries the next page number. When the
    work title heads the first page of every part, a page without the title continues
    the previous part unless its label, format or numbering differ. Otherwise only an
    unnumbered page without header text in the format of the previous page continues it.
    Pages joined without any label of their own are listed in ``inferred_pages``.
    """
    groups = []
    mapping = load_mapping()
    with fitz.open(pdf_path) as doc:
        pages = _page_evidence(doc, target_language, mapping, include_thumbnails)
        title_words = _title_words(pages, (read_score_metadata(doc) or {}).get("title"), mapping)
        previous_number = None
        previous_total = None
        previous_size = None
        for index, page in enumerate(pages):
            kind, identity, number, total = page["kind"], page["identity"], page["number"], page["total"]
            # When titles head the first page of every part, a page without one continues a part.
            untitled = bool(title_words) and not _starts_part(page["words"], title_words)
            previous = groups[-1] if groups else None
            open_part = (
                previous is not None
                and previous["kind"] in (("part", "score", "unknown") if title_words else ("part", "score"))
                # A complete numbered part has no further pages.
                and (previous_number is None or previous_total is None or previous_number < previous_total)
            )
            same_label = previous and identity == tuple(
                previous[field] for field in ("instrument", "voice", "key")
            )
            continuation = (
                open_part and previous["kind"] != "unknown"
                and previous_number is not None and number == previous_number + 1
                and (previous_total is None or (number <= previous_total and total in (None, previous_total)))
                and ((kind == previous["kind"] and same_label) or (kind == "unknown" and page["number_only"]))
            )
            attached = (
                not continuation and open_part
                and kind in ("part", "score", "unknown")
                and not page["blank"]
                and _similar_format(page["size"], previous_size)
                and (number is None or (previous_number is not None and number == previous_number + 1))
                and (
                    # A different label in the heading starts a part that lacks the title,
                    # while a different footer label is more likely misread.
                    (untitled and (kind == "unknown" or previous["kind"] == "unknown"
                                   or page["source"] == "footer" or _compatible(identity, previous)))
                    or (not title_words and kind == "unknown" and page["bare"])
                    or (not title_words and page["source"] == "footer" and _compatible(identity, previous))
                )
            )
            if attached:
                group = previous
                if kind == "unknown":
                    group["inferred_pages"].append(index)
                elif group["kind"] == "unknown":
                    # The first page lacked a readable label: take the label of its continuation.
                    group["inferred_pages"] = list(group["pages"])
                    group.update(kind=kind, instrument=identity[0], voice=identity[1], key=identity[2],
                                 name=_format_group_name(*identity))
                elif not _compatible(identity, group):
                    group["needs_review"] = True
                if number is None and previous_number is not None:
                    number = previous_number + 1
                total = total or previous_total
            elif continuation:
                group = previous
            else:
                instrument, voice, key = identity
                group = {
                    "name": _format_group_name(instrument if kind in ("part", "score") else "Unknown", voice, key),
                    "kind": kind,
                    "instrument": instrument,
                    "voice": voice,
                    "key": key,
                    "pages": [],
                    "raw_ocr": [],
                    "thumbnails": [],
                    "inferred_pages": [],
                    "needs_review": kind == "unknown" or bool(
                        kind in ("part", "score") and (
                            page["doubtful"]
                            or (same_label and number != 1) or (number or 0) > 1
                        )
                    ),
                }
                groups.append(group)

            group["pages"].append(index)
            group["raw_ocr"].append(page["raw_text"])
            if page["thumbnail"]:
                group["thumbnails"].append(page["thumbnail"])
            previous_number = number
            previous_total = total or (previous_total if continuation else None)
            previous_size = page["size"]

        # The same label twice is a second copy or a misread part number.
        labels = Counter(_label(group) for group in groups if group["kind"] == "part")
        for group in groups:
            if group["kind"] == "part" and labels[_label(group)] > 1:
                group["needs_review"] = True

        return {
            "groups": groups,
            "page_count": doc.page_count,
            "duplicate_candidates": _duplicate_candidates(doc, groups),
        }


_SAFE_NAME_RE = re.compile(r"[^\w\-. ]+", re.UNICODE)


def _sanitize_filename(name: str, max_length: int = 120) -> str:
    cleaned = _SAFE_NAME_RE.sub("_", name).strip()
    cleaned = re.sub(r"\s+", " ", cleaned)
    if not cleaned:
        cleaned = "Voice"
    return cleaned[:max_length]


def _unique_filename(directory: str, candidate: str) -> str:
    if not os.path.exists(os.path.join(directory, candidate)):
        return candidate
    stem, ext = os.path.splitext(candidate)
    n = 2
    while True:
        attempt = f"{stem} ({n}){ext}"
        if not os.path.exists(os.path.join(directory, attempt)):
            return attempt
        n += 1


def split_pdf_by_groups(
    pdf_path: str,
    groups: list[dict],
    output_dir: str,
    base_filename: str,
) -> list[str]:
    """
    Write one PDF per group into output_dir. Groups may select arbitrary
    (non-contiguous) page indices. Copy the source title and author when present.
    A group's optional ``assignment`` is stored as the confirmed assignment of
    its PDF; the generated filename alone never counts as a confirmation.
    Returns the list of created filenames.
    """
    stem, _ = os.path.splitext(base_filename)
    created: list[str] = []
    src = fitz.open(pdf_path)
    try:
        voice_metadata = read_score_metadata(src)
        for g in groups:
            pages = g.get("pages") or []
            if not pages:
                continue

            out = fitz.open()
            try:
                for p in pages:
                    if 0 <= p < src.page_count:
                        out.insert_pdf(src, from_page=p, to_page=p)

                if voice_metadata:
                    write_score_metadata(out, voice_metadata)

                safe_name = _sanitize_filename(g.get("name") or "Voice")
                target = _unique_filename(output_dir, f"{stem}_{safe_name}.pdf")
                out.save(os.path.join(output_dir, target))
                save_confirmed_assignment(
                    output_dir, target, g.get("assignment"),
                    source=os.path.basename(pdf_path), pages=list(pages),
                )
                created.append(target)
            finally:
                out.close()
    finally:
        src.close()
    return created
