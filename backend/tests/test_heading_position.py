"""Find the heading of a page that starts below an empty margin, as on the lower half of a cut sheet."""
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np
import pymupdf as fitz

from core.mapping import DEFAULT_MAPPING
from core.pdf_preparation import Preparation
from core.processor import first_print, header_share
from core.voice_split import analyze_pdf_voices

LABELS = ["Oboe", "1. Trompete in B", "2. Trompete in B", "Fagott"]
CUT = Preparation.model_validate({"standard": {"direction": "horizontal"}})


def two_parts_per_sheet(path, labels, scanned):
    """Two parts on each A4 sheet. The lower one keeps a margin of 80 points above its heading."""
    with fitz.open() as pdf:
        for first in range(0, len(labels), 2):
            with fitz.open() as drawn:
                page = drawn.new_page()
                half = page.rect.height / 2
                for label, top in zip(labels[first:first + 2], (25, half + 80)):
                    page.insert_text((50, top + 14), label, fontsize=14)
                    page.insert_text((230, top + 16), "Abendlied", fontsize=20)
                    for system in range(5):
                        for line in range(5):
                            y = top + 45 + system * 50 + line * 5
                            page.draw_line((50, y), (page.rect.width - 50, y), width=0.6)
                if scanned:
                    target = pdf.new_page()
                    target.insert_image(target.rect, pixmap=page.get_pixmap(dpi=200, colorspace=fitz.csGRAY))
                else:
                    pdf.insert_pdf(drawn)
        pdf.save(path)


class HeadingPositionTests(unittest.TestCase):
    def analyze(self, labels, scanned=False):
        with (TemporaryDirectory() as directory,
              patch("core.voice_split.load_mapping", return_value=DEFAULT_MAPPING)):
            path = Path(directory) / "set.pdf"
            two_parts_per_sheet(path, labels, scanned)
            return analyze_pdf_voices(str(path), "Deutsch", include_thumbnails=False, preparation=CUT)["groups"]

    def assertPartsFound(self, scanned):
        groups = self.analyze(LABELS, scanned)
        self.assertEqual([(g["instrument"], g["voice"], g["pages"]) for g in groups],
                         [("Oboe", "", [0]), ("Trompete", "1", [1]), ("Trompete", "2", [2]), ("Fagott", "", [3])])

    def test_finds_the_heading_of_the_lower_half_in_the_text_layer(self):
        self.assertPartsFound(scanned=False)

    @unittest.skipUnless(shutil.which("tesseract"), "Tesseract is not installed")
    def test_finds_the_heading_of_the_lower_half_of_a_scan(self):
        self.assertPartsFound(scanned=True)

    def test_measures_the_heading_from_the_first_printed_line(self):
        page = np.full((1000, 800), 255, np.uint8)
        self.assertIsNone(first_print(page))
        page[:8, 100:700] = 0  # The last line of the sheet above, cut in two.
        page[60:64, 400:404] = 0  # A speck.
        page[:, 795:] = 0  # The shadow at the edge of the scan.
        page[200:230, 100:300] = 0
        self.assertAlmostEqual(first_print(page), 0.2)
        for start, share in ((None, 0.15), (0.03, 0.15), (0.09, 0.15), (0.2, 0.26), (0.6, 0.15)):
            with self.subTest(start=start):
                self.assertAlmostEqual(header_share(start), share)

    def test_flags_a_part_without_the_number_its_siblings_have(self):
        groups = self.analyze(["1. Posaune in C", "Posaune in C", "2. Posaune in C", "Posaune in B"])
        self.assertEqual([("number_missing" in g["review_reasons"], g["needs_review"]) for g in groups],
                         [(False, False), (True, True), (False, False), (False, False)])


if __name__ == "__main__":
    unittest.main()
