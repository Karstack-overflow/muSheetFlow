"""Group continuation pages that have neither an instrument heading nor a page number."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import pymupdf as fitz

from core.voice_split import _ocr_upright, analyze_pdf_voices

A4 = fitz.paper_rect("a4")


def staves(page, top=140):
    # Draw a few five-line systems so that continuation pages carry ink like real parts.
    for system in range(6):
        y0 = top + system * 110
        for line in range(5):
            y = y0 + line * 8
            page.draw_line((50, y), (page.rect.width - 50, y), width=0.8)


def make_pdf(path, rows):
    """rows: (header text or None, kind) with kind 'staves', 'blank', 'landscape' or 'scan'."""
    with fitz.open() as pdf:
        for header, kind in rows:
            if kind == "scan":
                with fitz.open() as tmp:
                    source = tmp.new_page(width=A4.width, height=A4.height)
                    staves(source)
                    pixmap = source.get_pixmap(dpi=100, colorspace=fitz.csGRAY)
                page = pdf.new_page(width=A4.width, height=A4.height)
                page.insert_image(page.rect, pixmap=pixmap)
                continue
            rect = fitz.paper_rect("a4-l") if kind == "landscape" else A4
            page = pdf.new_page(width=rect.width, height=rect.height)
            if header:
                for index, line in enumerate(header.splitlines()):
                    page.insert_text((50, 40 + index * 22), line, fontsize=16)
            if kind != "blank":
                staves(page)
        pdf.save(path)


def analyze(rows, ocr=""):
    with TemporaryDirectory() as directory:
        path = Path(directory) / "set.pdf"
        make_pdf(path, rows)
        with patch("core.voice_split._ocr_margin", return_value=(ocr, ocr)):
            return analyze_pdf_voices(str(path), "English", include_thumbnails=False)


class UnnumberedContinuationTests(unittest.TestCase):
    def test_attaches_headerless_pages_to_parts_and_score(self):
        result = analyze([
            ("Full Score", "staves"),
            (None, "staves"),
            ("Flute 1", "staves"),
            (None, "staves"),
            (None, "staves"),
            ("Clarinet 2 in Bb", "staves"),
            (None, "scan"),
        ])
        groups = result["groups"]
        self.assertEqual([g["pages"] for g in groups], [[0, 1], [2, 3, 4], [5, 6]])
        self.assertEqual([g["inferred_pages"] for g in groups], [[1], [3, 4], [6]])
        self.assertIn("inferred_continuation", groups[1]["review_reasons"])
        self.assertFalse(any(g["needs_review"] for g in groups))

    def test_tolerates_scan_noise_and_performance_directions(self):
        for ocr in ("~ =- f p", "a tempo nit,", "Più mosso  rit."):
            with self.subTest(ocr=ocr):
                result = analyze([("Horn 1 in F", "staves"), (None, "scan")], ocr=ocr)
                self.assertEqual([g["pages"] for g in result["groups"]], [[0, 1]])
        result = analyze([("Horn 1 in F", "staves"), ("Allegro moderato", "staves")])
        self.assertEqual([g["pages"] for g in result["groups"]], [[0, 1]])
        result = analyze([("Horn 1 in F", "staves"), (None, "scan")], ocr="Allegretto brilliante")
        self.assertEqual([g["pages"] for g in result["groups"]], [[0, 1]])

    def test_ocr_leaves_out_notation_read_as_words(self):
        # Tesseract output for a margin: a label whose key it is unsure of, notation read
        # as letters (including something like an instrument), and a tempo marking.
        words = [
            ("Klarinette", 95, 1), ("1", 70, 1), ("B", 40, 1),
            ("SY", 26, 2), ("CORNE", 37, 2), ("ARR", 13, 2),
            ("meme", 35, 3), ("Pl", 88, 3),
            ("Allegretto", 92, 4),
        ]
        data = {
            "text": [word for word, _, _ in words], "conf": [str(conf) for _, conf, _ in words],
            "block_num": [1] * len(words), "par_num": [1] * len(words),
            "line_num": [line for _, _, line in words],
        }
        with patch("core.voice_split.pytesseract.image_to_data", return_value=data):
            text, confident, score = _ocr_upright(None)
        self.assertEqual(text, "Klarinette 1 B\nSY CORNE ARR\nmeme Pl\nAllegretto")
        self.assertEqual(confident, "Klarinette 1 B\nPl\nAllegretto")
        self.assertEqual(score, len("Klarinette") + len("Allegretto"))

    def test_scanned_title_or_name_without_instrument_needs_review(self):
        for ocr in ("Serenade am See", "Andreas Muster"):
            with self.subTest(ocr=ocr):
                groups = analyze([("Horn 1 in F", "staves"), (None, "scan")], ocr=ocr)["groups"]
                self.assertEqual([g["pages"] for g in groups], [[0], [1]])
                self.assertTrue(groups[1]["needs_review"])

    def test_a_blank_page_ends_the_part_and_needs_no_review(self):
        groups = analyze([("Flute 1", "staves"), (None, "blank"), ("Oboe", "staves")])["groups"]
        self.assertEqual([(g["kind"], g["pages"], g["needs_review"]) for g in groups],
                         [("part", [0], False), ("blank", [1], False), ("part", [2], False)])

    def test_leaves_pages_with_unrecognized_text_or_other_format_for_review(self):
        # A repeated work title may be a new part whose instrument name was missed.
        for row in (("Serenade am See", "staves"), (None, "landscape")):
            with self.subTest(row=row):
                groups = analyze([("Flute 1", "staves"), row])["groups"]
                self.assertEqual([g["pages"] for g in groups], [[0], [1]])
                self.assertEqual(groups[1]["kind"], "unknown")
                self.assertTrue(groups[1]["needs_review"])
                self.assertEqual(groups[0]["inferred_pages"], [])

    def test_does_not_continue_after_unknown_roles_or_a_complete_numbered_part(self):
        for rows in (
            [("Cover page", "staves"), (None, "staves")],
            [("Flute 1\nPage 1/1", "staves"), (None, "staves")],
            [("Flute 1\n2/2", "staves"), (None, "staves")],
        ):
            with self.subTest(first=rows[0][0]):
                groups = analyze(rows)["groups"]
                self.assertEqual([g["pages"] for g in groups], [[0], [1]])
                self.assertTrue(groups[1]["needs_review"])

    def test_inferred_page_keeps_numbering_in_step(self):
        groups = analyze([
            ("Trumpet 1\nPage 1/3", "staves"),
            (None, "staves"),
            ("Page 3/3", "staves"),
            ("Trumpet 2", "staves"),
        ])["groups"]
        self.assertEqual([g["pages"] for g in groups], [[0, 1, 2], [3]])
        self.assertEqual(groups[0]["inferred_pages"], [1])
        self.assertFalse(groups[0]["needs_review"])


if __name__ == "__main__":
    unittest.main()
