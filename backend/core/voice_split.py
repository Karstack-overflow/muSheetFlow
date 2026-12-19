import base64
import io
import os
import re
import unicodedata
from collections import Counter
from hashlib import sha256

import fitz

from core.mapping import load_mapping, standardize_header
from core.processor import is_blank_page, pdf_page_to_image, read_header_ocr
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
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    for kind, headings in _PAGE_ROLES.items():
        if any(line.casefold().strip(" :.") in headings for line in lines[:2]):
            return kind, _UNKNOWN
    identities = {standardize_header(line, target_language, mapping) for line in lines}
    identities.discard(None)
    if len(identities) == 1:
        identity = identities.pop()
        score_names = {"Full Score", "Partitur"}
        return ("score" if identity[0] in score_names else "part"), identity
    return "unknown", _UNKNOWN


def _fold(word):
    return "".join(c for c in unicodedata.normalize("NFKD", word.casefold()) if not unicodedata.combining(c))


def _margin_text(page, top, bottom):
    # Text coordinates are unrotated, while the header is relative to the visible page.
    rect = page.rect
    return page.get_text(
        clip=fitz.Rect(0, rect.height * top, rect.width, rect.height * bottom)
        * page.derotation_matrix,
        sort=True,
    )


def _page_evidence(page, target_language, mapping, want_thumbnail):
    header = _margin_text(page, 0, 0.15)
    footer = _margin_text(page, 0.92, 1)
    number, total = _pagination(header + "\n" + footer)
    kind, identity = _header_identity(header, target_language, mapping)
    image = None
    if kind == "unknown" and (not header.strip() or page.get_images()):
        image = pdf_page_to_image(page, dpi=150)
        ocr = read_header_ocr(image)
        kind, identity = _header_identity(ocr, target_language, mapping)
        number, total = _pagination(ocr + "\n" + header + "\n" + footer)
        header = ocr or header
    thumbnail = None
    if want_thumbnail:
        if image is None:
            image = pdf_page_to_image(page, dpi=100)
        thumbnail = _make_thumbnail_b64(image)
    number_only = all(
        _PAGE_NUMBER.fullmatch(line.strip()) for line in header.splitlines() if line.strip()
    )
    # A page without header words, apart from performance directions, may continue a part.
    bare = (
        kind == "unknown" and number is None
        and all(_fold(word) in _DIRECTIONS for word in _HEADER_WORD.findall(header))
        and not (image is not None and is_blank_page(image))
    )
    return kind, identity, number, total, number_only, bare, " ".join(header.split()), thumbnail


def _page_fingerprint(page):
    pixmap = page.get_pixmap(dpi=72, colorspace=fitz.csGRAY, annots=False)
    return (pixmap.width, pixmap.height, sha256(pixmap.samples).digest())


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
    """Group ordered continuations and flag ambiguous pages.

    A continuation either carries the next page number or, as an unnumbered
    continuation, has a non-blank page with no header text in the format of the
    previous page. Unnumbered continuations are listed in ``inferred_pages``.
    """
    groups = []
    mapping = load_mapping()
    previous_number = None
    previous_total = None
    previous_size = None
    with fitz.open(pdf_path) as doc:
        for page in doc:
            kind, identity, number, total, number_only, bare, raw_text, thumbnail = _page_evidence(
                page, target_language, mapping, include_thumbnails
            )
            size = (round(page.rect.width), round(page.rect.height))
            previous = groups[-1] if groups else None
            same_label = previous and identity == tuple(
                previous[field] for field in ("instrument", "voice", "key")
            )
            continuation = (
                previous
                and previous["kind"] in ("part", "score")
                and previous_number is not None and number == previous_number + 1
                and (previous_total is None or (number <= previous_total and total in (None, previous_total)))
                and ((kind == previous["kind"] and same_label) or (kind == "unknown" and number_only))
            )
            inferred = (
                not continuation and bare
                and previous and previous["kind"] in ("part", "score")
                and size == previous_size
                # A complete numbered part has no further pages.
                and (previous_number is None or previous_total is None or previous_number < previous_total)
            )
            if inferred:
                group = previous
                group["inferred_pages"].append(page.number)
                number = previous_number + 1 if previous_number is not None else None
                total = previous_total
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
                        kind in ("part", "score") and ((same_label and number != 1) or (number or 0) > 1)
                    ),
                }
                groups.append(group)

            group["pages"].append(page.number)
            group["raw_ocr"].append(raw_text)
            if thumbnail:
                group["thumbnails"].append(thumbnail)
            previous_number = number
            previous_total = total or (previous_total if continuation else None)
            previous_size = size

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
