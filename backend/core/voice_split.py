import base64
import io
import os
import re
import unicodedata
from collections import Counter, defaultdict, deque
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256

import cv2
import pymupdf as fitz
import numpy as np
import pytesseract
from PIL import Image

from core.clefs import CLEF_NAMES, UNPITCHED, detect_clef
from core.mapping import load_mapping
from core.part_labels import SCORE_NAMES, combined_label, edit_distance, find_labels, fold, read_label, vocabulary
from core.pdf_preparation import Preparation
from core.piece_split import BookSplit
from core.processor import OCR_SLOTS, OCR_WORKERS, first_print, header_share, ocr_input, pdf_page_to_image
from core.score_metadata import read_score_metadata, write_score_metadata
from core.voice_assignments import file_digest, save_confirmed_assignment


def _format_group_name(instrument: str, voice: str, key: str) -> str:
    parts = [instrument or "Unknown"]
    if voice:
        parts.append(str(voice))
    if key:
        parts.append(str(key))
    return " ".join(parts)


# Large enough for a turned page to keep the full preview width.
_THUMBNAIL_SIZE = 800


def _make_thumbnail_b64(image_pil, turn: int = 0, max_width: int = 480, quality: int = 75) -> str:
    """Encode a small preview, turned upright by quarter turns counterclockwise."""
    img = image_pil.rotate(90 * turn, expand=True) if turn else image_pil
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
    brillante brilliante grazioso giocoso scherzando energico leggiero leggero misterioso
    pesante tranquillo animato agitato risoluto deciso marziale semplice calmo moto
""".split())
_PAGE_WORDS = {"page", "seite", "pagina", "seiten", "pages"}
# Margins searched for the part label: the heading, and the footer that some publishers
# repeat on every page of a part. header_share gives the height of the heading.
_FOOTER_SHARE = 0.08
_OCR_DPI = 300
# Tesseract also "reads" notes and staff lines in a margin, with low confidence. Printed
# text such as a part label is read with 85 to 96, notation rarely above 60. Short
# tokens beside a confidently read word, such as the key in "Klarinette 1 in B", are
# often read with less and are kept.
_MIN_CONFIDENCE = 60
_SURE_CONFIDENCE = 80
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


def _header_identity(text, target_language, mapping, ignore=frozenset()):
    """Return (kind, identity, doubtful) for the text of one margin."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    for kind, headings in _PAGE_ROLES.items():
        if any(line.casefold().strip(" :.") in headings for line in lines[:2]):
            return kind, _UNKNOWN, False
    found = read_label(lines, target_language, mapping, ignore)
    if found:
        identity, doubtful = found
        return ("score" if identity[0] in SCORE_NAMES else "part"), identity, doubtful
    if _staff_names(lines, target_language, mapping, ignore):
        # Several instruments named on lines of their own label the staves of a score.
        # A saved mapping may lack the score entry.
        score = next((entry for entry in mapping if entry.get("English") == "Full Score"),
                     {"English": "Full Score", "Deutsch": "Partitur"})
        return "score", (score.get(target_language) or score["English"], "", ""), True
    combined = combined_label(lines, target_language, mapping, ignore)
    if combined:
        return "part", combined, True
    return "unknown", _UNKNOWN, False


def _staff_names(lines, target_language, mapping, ignore):
    # A part often opens with its instrument, alternatives such as "Piano" and "Keyboard"
    # included, while a score opens with the title above the staff names.
    instruments = set()
    for line in lines[1:]:
        if len(line.split()) > 2:
            continue
        labels = find_labels([line], target_language, mapping, ignore)
        if len(labels) == 1 and not labels[0].fuzzy and not (labels[0].voice or labels[0].key):
            instruments.add(labels[0].instrument)
    return len(instruments) >= 2


def _readable(text):
    """Some notation programs embed fonts without a usable text layer: only control codes."""
    characters = [c for c in text if not c.isspace()]
    unreadable = sum(c == "\ufffd" or unicodedata.category(c) in ("Cc", "Co", "Cn", "Cs")
                     for c in characters)
    return unreadable <= 0.1 * len(characters)


def _margin_text(page, top, bottom):
    """The text of one margin and all its characters, control codes included."""
    # Text coordinates are unrotated, while the header is relative to the visible page.
    rect = page.rect
    clip = (fitz.Rect(0, rect.height * top, rect.width, rect.height * bottom)
            * page.derotation_matrix)
    # Before version 2.3 PyMuPDF leaves control codes out of sorted text. What is left of an
    # unusable text layer, such as "!#$", would then pass for readable.
    blocks = page.get_text("rawdict", clip=clip, flags=fitz.TEXTFLAGS_TEXT)["blocks"]
    characters = "".join(char["c"] for block in blocks for line in block.get("lines", ())
                         for span in line["spans"] for char in span["chars"])
    return page.get_text(clip=clip, sort=True), characters


def _first_word(page):
    """Where the text layer starts, as a share of the visible height, or None."""
    words = page.get_text("words", clip=page.rect * page.derotation_matrix)
    tops = [(fitz.Rect(word[:4]) * page.rotation_matrix).y0 / page.rect.height for word in words]
    # A line cut in two at the top edge belongs to the sheet above.
    return min((top for top in tops if top > 0.005), default=None)


def _ocr_upright(image):
    """OCR a margin: (text, confident text, score of how confidently it reads upright).

    Sparse-text mode also finds a label between title, tempo and composer. The confident
    text leaves out words that are more likely notation read as letters.
    """
    with OCR_SLOTS:
        data = pytesseract.image_to_data(
            image, lang="eng+deu+ita+fra", config="--psm 11", output_type=pytesseract.Output.DICT,
            timeout=60,
        )
    lines = {}
    sure = set()
    score = 0
    for index, word in enumerate(data["text"]):
        word = word.strip()
        if not word:
            continue
        confidence = float(data["conf"][index])
        key = (data["block_num"][index], data["par_num"][index], data["line_num"][index])
        lines.setdefault(key, []).append((word, confidence))
        if len(word) >= 3 and confidence >= _SURE_CONFIDENCE:
            sure.add(key)
            # Text read upside down yields many words, but few with high confidence.
            score += len(word)
    text = "\n".join(" ".join(word for word, _ in words) for words in lines.values())
    confident = (
        " ".join(word for word, confidence in words if key in sure or confidence >= _MIN_CONFIDENCE)
        for key, words in lines.items()
    )
    return text, "\n".join(line for line in confident if line), score


def _ocr_margin(image):
    """OCR one margin strip: (text, confident text)."""
    text, confident, _ = _ocr_upright(image)
    return text, confident


def _read_headers(margins):
    """OCR the header of each possible upright orientation: [(text, score, confident text)]."""
    if len(margins) == 1:
        text, confident = _ocr_margin(margins[0][0])
        return [(text, 0, confident)]
    return [(text, score, confident) for text, confident, score in map(_ocr_upright, (h for h, _ in margins))]


def _margin_key(margins):
    """Match OCR inputs only within one analysis, never use these keys to drop pages."""
    return tuple((strip.size, sha256(strip.tobytes()).digest()) if strip is not None else None
                 for pair in margins for strip in pair)


def _read_scan(margins, target_language, mapping):
    """Keep only the footers we may still need after the vote on orientation."""
    readings = _read_headers(margins)
    # A view of a strip retains the entire 300 DPI page. Copy just the strip.
    footers = []
    for (header, _, _), (_, footer) in zip(readings, margins):
        needed = footer is not None and _header_identity(header, target_language, mapping)[0] == "unknown"
        footers.append(ocr_input(footer) if needed else None)
    return readings, footers


def _choose_orientations(readings):
    """Pick the orientation of each turned page; undecided pages follow the set's majority.

    readings maps a page to its [(header text, score, confident text), ...] for both turns.
    """
    def decided(scores):
        best = max(range(len(scores)), key=scores.__getitem__)
        rest = max(score for index, score in enumerate(scores) if index != best)
        return best if scores[best] >= 2 * rest + 5 else None

    votes = Counter()
    choices = {}
    for page, reading in readings.items():
        scores = [score for _, score, _ in reading]
        choices[page] = decided(scores) if len(reading) > 1 else 0
        if len(reading) > 1 and choices[page] is not None:
            votes[choices[page]] += 1
    majority = votes.most_common(1)[0][0] if votes else None
    for page, reading in readings.items():
        if choices[page] is None:
            scores = [score for _, score, _ in reading]
            choices[page] = majority if majority is not None else max(range(len(scores)), key=scores.__getitem__)
    return choices


def _staves_run_vertically(image):
    """Marching cards are often scanned turned by 90 degrees: their staff lines run vertically."""
    # A coarse image keeps slightly skewed staff lines connected.
    small = cv2.resize(image, (image.shape[1] // 6, image.shape[0] // 6), interpolation=cv2.INTER_AREA)
    _, ink = cv2.threshold(small, 200, 255, cv2.THRESH_BINARY_INV)
    length = max(small.shape) // 10
    lines = [
        np.count_nonzero(cv2.morphologyEx(ink, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, shape)))
        for shape in ((length, 1), (1, length))
    ]
    return lines[1] > 3 * lines[0] and lines[1] > 0.002 * small.size


def _render_scan(page):
    pixmap = page.get_pixmap(dpi=_OCR_DPI, colorspace=fitz.csGRAY, annots=False)
    image = np.frombuffer(pixmap.samples, np.uint8).reshape(pixmap.height, pixmap.width)
    blank = np.count_nonzero(image < 220) < 0.005 * image.size
    # A turned page is read both ways, and upright in case the staff lines misled.
    turns = (-1, 1, 0) if not blank and _staves_run_vertically(image) else (0,)
    margins = []
    for turn in turns:
        upright = np.rot90(image, turn)
        header = upright[: int(upright.shape[0] * header_share(first_print(upright)))]
        footer = upright[int(upright.shape[0] * (1 - _FOOTER_SHARE)):]
        margins.append((ocr_input(header), None if blank else ocr_input(footer)))
    return margins, blank, Image.fromarray(image)


AnalysisProgress = Callable[[str, int, int], None]


def _ignore_progress(phase: str, done: int, total: int) -> None:
    pass


def _page_evidence(doc, target_language, mapping, want_thumbnail, report):
    """Read header and footer of every page; scanned margins are OCRed in parallel."""
    pages = []
    pending = deque()
    report("render", 0, len(doc))
    with ThreadPoolExecutor(max_workers=OCR_WORKERS) as pool:
        headers, scans = {}, {}
        for page in doc:
            header, header_characters = _margin_text(page, 0, header_share(_first_word(page)))
            footer, footer_characters = _margin_text(page, 1 - _FOOTER_SHARE, 1)
            if not _readable(header_characters + footer_characters):
                header = footer = ""
            evidence = {"header": header, "footer": footer, "blank": False,
                        "size": (page.rect.width, page.rect.height), "thumbnail": None, "turn": 0}
            kind = _header_identity(header, target_language, mapping)[0]
            image = None
            if kind == "unknown" and (not header.strip() or page.get_images()):
                # Apply backpressure when rendering outruns Tesseract.
                if len(pending) >= 2 * OCR_WORKERS:
                    pending.popleft().result()
                margins, evidence["blank"], image = _render_scan(page)
                key = _margin_key(margins)
                if key not in scans:
                    scans[key] = pool.submit(_read_scan, margins, target_language, mapping)
                    pending.append(scans[key])
                headers[page.number] = scans[key]
            if want_thumbnail:
                if image is None:
                    image = pdf_page_to_image(page, dpi=100)
                image.thumbnail((_THUMBNAIL_SIZE, _THUMBNAIL_SIZE))
                evidence["thumbnail"] = image  # Encoded once the orientation is known.
            pages.append(evidence)
            report("render", len(pages), len(doc))
        # Vote in page order even when OCR finishes out of order or a reading is reused.
        readings, strips = {}, {}
        if headers:
            report("headers", 0, len(headers))
            for done, (number, future) in enumerate(headers.items(), 1):
                readings[number], strips[number] = future.result()
                report("headers", done, len(headers))
        footers, submitted = {}, {}
        for number, turn in _choose_orientations(readings).items():
            header, _, confident = readings[number][turn]
            pages[number]["header"] = header or pages[number]["header"]
            pages[number]["confident_header"] = confident
            pages[number]["turn"] = (-1, 1, 0)[turn] if len(readings[number]) > 1 else 0
            footer_image = strips[number][turn]
            if footer_image is not None:
                # Pages with identical strips share the same future and orientation.
                key = headers[number], turn
                if key not in submitted:
                    submitted[key] = pool.submit(_ocr_margin, footer_image)
                footers[number] = submitted[key]
        if footers:
            report("footers", 0, len(footers))
            for done, (number, future) in enumerate(footers.items(), 1):
                # Ignore weak OCR hits from the notes on unlabeled pages.
                pages[number]["footer"] = future.result()[1] + "\n" + pages[number]["footer"]
                report("footers", done, len(footers))
    for evidence in pages:
        if evidence["thumbnail"]:
            evidence["thumbnail"] = _make_thumbnail_b64(evidence["thumbnail"], evidence["turn"])
        evidence["words"] = {fold(word) for word in _HEADER_WORD.findall(evidence["header"])}
        evidence["confident_words"] = {
            fold(word) for word in _HEADER_WORD.findall(evidence.get("confident_header", evidence["header"]))
        }
    return pages


def _classify(evidence, target_language, mapping, title_words):
    # Title words never name the instrument: "Trompeten-Echo" is no trumpet part.
    header, footer = evidence["header"], evidence["footer"]
    kind, identity, doubtful = _header_identity(header, target_language, mapping, title_words)
    source = "header"
    if kind == "unknown" and not evidence["blank"]:
        footer_kind, footer_identity, footer_doubtful = _header_identity(
            footer, target_language, mapping, title_words
        )
        if footer_kind in ("part", "score"):
            kind, identity, doubtful, source = footer_kind, footer_identity, footer_doubtful, "footer"
    if kind == "unknown":
        source = None
    number, total = _pagination(header + "\n" + footer)
    evidence.update(
        kind=kind, identity=identity, doubtful=doubtful, source=source,
        number=number, total=total,
        number_only=all(
            _PAGE_NUMBER.fullmatch(line.strip()) for line in header.splitlines() if line.strip()
        ),
        # A page without header words, apart from performance directions, may continue a part.
        # Notation that OCR reads as words with low confidence does not count.
        bare=(kind == "unknown" and number is None and evidence["confident_words"] <= _DIRECTIONS
              and not evidence["blank"]),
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


def _title_count(words, title_words):
    return sum(
        word in title_words
        or (len(word) >= 6 and any(edit_distance(word, title, 1) <= 1 for title in title_words))
        for word in words
    )


def _title_threshold(pages, title_words):
    """Title words a first page needs.

    Movement titles such as "Vienna Woods" recur on later pages of a part, so a page
    needs a good part of the full title block, and at least two words of it.
    """
    counts = sorted(count for count in (_title_count(page["words"], title_words) for page in pages) if count)
    typical = counts[int(0.9 * (len(counts) - 1))] if counts else 0
    return max(min(2, len(title_words)), round(0.4 * typical))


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
    # Only a match at output resolution, including colour and visible annotations,
    # may hide a page. Comparing aligned ink alone misses small musical changes.
    pixmap = page.get_pixmap(dpi=_OCR_DPI, colorspace=fitz.csRGB, annots=True)
    return pixmap.width, pixmap.height, sha256(pixmap.samples_mv).digest()


def _label(group):
    return group["instrument"], group["voice"], group["key"]


# Ink of a page that a copy of the same print covers after alignment. Scans of one print
# reach about 0.94 and more, while parts that differ only in their clef stay below 0.87.
_SAME_PRINT = 0.92


def _page_ink(page):
    pixmap = page.get_pixmap(dpi=75, colorspace=fitz.csGRAY, annots=False)
    image = np.frombuffer(pixmap.samples, np.uint8).reshape(pixmap.height, pixmap.width)
    return (image < 160).astype(np.uint8)


def _same_print(ink, other):
    """True if two pages show the same print, scanned with a small offset."""
    height, width = min(ink.shape[0], other.shape[0]), min(ink.shape[1], other.shape[1])
    ink, other = ink[:height, :width], other[:height, :width]
    if not ink.any() or not other.any():
        return False
    (dx, dy), _ = cv2.phaseCorrelate(ink.astype(np.float32), other.astype(np.float32))
    ink = cv2.warpAffine(ink, np.float32([[1, 0, dx], [0, 1, dy]]), (width, height))
    if not ink.any():
        return False
    kernel = np.ones((5, 5), np.uint8)

    def covered(first, second):
        return np.count_nonzero(first & cv2.dilate(second, kernel)) / np.count_nonzero(first)

    return min(covered(ink, other), covered(other, ink)) >= _SAME_PRINT


def _copies(doc, groups, report=_ignore_progress):
    """Find parts that occur as several copies of one print.

    Return exact copy sets and candidate pairs (including merely similar prints).
    """
    labels = Counter(_label(group) for group in groups if group["kind"] == "part")
    inks = {}

    def ink(index):
        if index not in inks:
            inks[index] = _page_ink(doc[index])
        return inks[index]

    # Only identical renderings share a card. Keep near matches as separate prints,
    # so a later exact copy of either version can still join the right one.
    prints = defaultdict(dict)
    candidates = []
    for index, group in enumerate(groups):
        report("copies", index, len(groups))
        if group["kind"] != "part" or labels[_label(group)] < 2:
            continue
        pages = group["pages"]
        versions = prints[(_label(group), len(pages), group["clef"])]
        signature = tuple(_page_fingerprint(doc[page]) for page in pages)
        if signature in versions:
            members = versions[signature]
            members.append(index)
            candidates.append({"groups": [members[0], index], "reason": "identical_rendering"})
            continue
        for members in versions.values():
            first = members[0]
            if all(_same_print(ink(a), ink(b)) for a, b in zip(groups[first]["pages"], pages)):
                candidates.append({"groups": [first, index], "reason": "same_print"})
                break
        versions[signature] = [index]
    copies = {
        member: {"of": members[0], "number": number, "count": len(members)}
        for versions in prints.values() for members in versions.values() if len(members) > 1
        for number, member in enumerate(members, 1)
    }
    report("copies", len(groups), len(groups))
    return copies, candidates


def analyze_pdf_voices(
    pdf_path: str,
    target_language: str = "Deutsch",
    include_thumbnails: bool = True,
    report: AnalysisProgress = _ignore_progress,
    preparation: Preparation | None = None,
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
        if preparation:
            preparation.apply(doc)
        pages = _page_evidence(doc, target_language, mapping, include_thumbnails, report)
        report("group", 0, len(pages))
        title_words = _title_words(pages, (read_score_metadata(doc) or {}).get("title"), mapping)
        for page in pages:
            _classify(page, target_language, mapping, title_words)
        needed = _title_threshold(pages, title_words)
        previous_number = None
        previous_total = None
        previous_size = None
        for index, page in enumerate(pages):
            kind, identity, number, total = page["kind"], page["identity"], page["number"], page["total"]
            # When titles head the first page of every part, a page without one continues a part.
            untitled = bool(title_words) and _title_count(page["words"], title_words) < needed
            previous = groups[-1] if groups else None
            open_part = (
                previous is not None
                and not page["blank"]
                and _similar_format(page["size"], previous_size)
                and (previous_total is None or total in (None, previous_total))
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
                and ((kind == previous["kind"] and same_label) or (kind == "unknown" and page["number_only"]))
            )
            attached = (
                not continuation and open_part
                and kind in ("part", "score", "unknown")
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
                    if "conflicting_footer" not in group["review_reasons"]:
                        group["review_reasons"].append("conflicting_footer")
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
                    "clef": "",
                    "pages": [],
                    "raw_ocr": [],
                    "thumbnails": [],
                    "turns": [],
                    "inferred_pages": [],
                    "review_reasons": [],
                    "needs_review": False,
                }
                reasons = group["review_reasons"]
                if kind == "unknown" and page["blank"] and not page["words"]:
                    group["kind"] = "blank"  # The back of a sheet: nothing to check, nothing to print.
                elif kind == "unknown":
                    reasons.append("unknown_part")
                elif kind in ("part", "score"):
                    if page["doubtful"]:
                        reasons.append("uncertain_label")
                    if same_label and number != 1:
                        reasons.append("repeated_label")
                    if (number or 0) > 1:
                        reasons.append("starts_after_page_one")
                group["needs_review"] = bool(reasons)
                groups.append(group)

            # A continuation can carry a guessed label or only partly agree with the
            # first page (e.g. Horn I & III followed by I & II). Keep the evidence visible.
            if attached or continuation:
                voice = identity[1]
                if voice and group["voice"] and voice != group["voice"] and _compatible(identity, group):
                    if "conflicting_voice" not in group["review_reasons"]:
                        group["review_reasons"].append("conflicting_voice")
                if page["doubtful"] and "uncertain_label" not in group["review_reasons"]:
                    group["review_reasons"].append("uncertain_label")
                group["needs_review"] = bool(group["review_reasons"])
            group["pages"].append(index)
            group["raw_ocr"].append(page["raw_text"])
            group["turns"].append(page["turn"])
            if page["thumbnail"]:
                group["thumbnails"].append(page["thumbnail"])
            previous_number = number
            previous_total = total or (previous_total if continuation else None)
            previous_size = page["size"]
            report("group", index + 1, len(pages))

        clef_names = CLEF_NAMES.get(target_language, CLEF_NAMES["English"])
        report("clefs", 0, len(groups))
        for done, group in enumerate(groups, 1):
            if group["kind"] == "part" and group["instrument"] not in UNPITCHED:
                first = group["pages"][0]
                clef = detect_clef(doc[first], pages[first]["turn"])
                group["clef"] = clef_names[clef] if clef else ""
            report("clefs", done, len(groups))
        copies, candidates = _copies(doc, groups, report)
        # The same label on different prints is a misread part number or a version that
        # differs in what OCR cannot see. Copies of one print are fine, and so are versions
        # whose clefs were all read and all differ.
        prints = defaultdict(list)
        for index, group in enumerate(groups):
            if group["kind"] == "part" and copies.get(index, {}).get("number", 1) == 1:
                prints[_label(group)].append(group["clef"])
        for index, group in enumerate(groups):
            copy = copies.get(index)
            if copy and copy["number"] > 1:
                # A further copy starts with the label of the part before it, which alone
                # would flag it; the pages are the same as those of its first copy.
                first = groups[copy["of"]]
                group["needs_review"] = first["needs_review"]
                group["review_reasons"] = list(first["review_reasons"])
        numbered = defaultdict(set)
        for group in groups:
            if group["kind"] == "part" and group["voice"]:
                numbered[group["instrument"]].add(group["key"])
        for index, group in enumerate(groups):
            keys = numbered.get(group["instrument"])
            if (group["kind"] == "part" and not group["voice"] and group["instrument"] not in UNPITCHED
                    and keys and (not group["key"] or group["key"] in keys)):
                # OCR loses a small roman numeral more easily than the instrument.
                group["needs_review"] = True
                group["review_reasons"].append("number_missing")
            # These headings often include a second name or a transposition on a damaged line.
            if group["instrument"] in {"Althorn", "Alto Horn", "Bassflügelhorn", "Bass Flugelhorn",
                                       "Basstrompete", "Bass Trumpet"} and not group["key"]:
                group["needs_review"] = True
                group["review_reasons"].append("key_missing")
            clefs = prints[_label(group)] if group["kind"] == "part" else []
            if len(clefs) > 1 and not (all(clefs) and len(set(clefs)) == len(clefs)):
                group["needs_review"] = True
                group["review_reasons"].append("same_label_different_prints")
            if group["inferred_pages"]:
                group["review_reasons"].append("inferred_continuation")
            group["copy"] = copies.get(index)

        return {
            "groups": groups,
            "page_count": doc.page_count,
            "duplicate_candidates": candidates,
        }


_SAFE_NAME_RE = re.compile(r"[^\w\-. ]+", re.UNICODE)


def _sanitize_filename(name: str, max_length: int = 120) -> str:
    cleaned = _SAFE_NAME_RE.sub("_", name).strip()
    cleaned = re.sub(r"\s+", " ", cleaned)
    if not cleaned:
        cleaned = "Voice"
    return cleaned[:max_length]


def _unique_filename(directory: str, candidate: str, reserved: set[str]) -> str:
    if candidate not in reserved and not os.path.exists(os.path.join(directory, candidate)):
        return candidate
    stem, ext = os.path.splitext(candidate)
    n = 2
    while True:
        attempt = f"{stem} ({n}){ext}"
        if attempt not in reserved and not os.path.exists(os.path.join(directory, attempt)):
            return attempt
        n += 1


def split_pdf_by_groups(
    pdf_path: str,
    groups: list[dict],
    output_dir: str,
    base_filename: str,
    *,
    source_revision: str | None = None,
    reserved_filenames: set[str] | None = None,
    preparation: Preparation | None = None,
    book: BookSplit | None = None,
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
    source_revision = source_revision or file_digest(pdf_path)
    reserved = reserved_filenames or set()
    src = fitz.open(pdf_path)
    try:
        layout = preparation.apply(src) if preparation else None
        if book:
            if layout is None:
                layout = Preparation().layout(src)
            book.apply(src, layout)
        # A book title and its author do not describe the individual works.
        voice_metadata = {} if book else read_score_metadata(src)
        for g in groups:
            pages = g.get("pages") or []
            if not pages:
                continue

            out = fitz.open()
            try:
                for p in pages:
                    if not 0 <= p < src.page_count:
                        raise ValueError(f"Page index out of range: {p}")
                    out.insert_pdf(src, from_page=p, to_page=p)

                if voice_metadata:
                    write_score_metadata(out, voice_metadata)

                safe_name = _sanitize_filename(g.get("name") or "Voice")
                target = _unique_filename(output_dir, f"{stem}_{safe_name}.pdf", reserved)
                # Stable bytes let an unchanged piece keep its review on a repeat split.
                out.save(os.path.join(output_dir, target), no_new_id=book is not None)
                save_confirmed_assignment(
                    output_dir, target, g.get("assignment"),
                    source=os.path.basename(pdf_path), pages=list(pages), source_revision=source_revision,
                    source_regions=[layout[p] for p in pages] if layout else None,
                )
                created.append(target)
            finally:
                out.close()
    finally:
        src.close()
    return created
