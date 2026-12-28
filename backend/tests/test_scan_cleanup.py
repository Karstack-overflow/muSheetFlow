"""Clean generated black-and-white pages. Notes, dots and lines must stay."""
from tempfile import TemporaryDirectory
import unittest

import cv2
import numpy as np
import pymupdf as fitz

from core.processor import process_pdf_document_pct
from core.scan_cleanup import STAINED, clean_scan

LINES = range(200, 260, 14)
DOTS = [(x, 180) for x in range(120, 700, 60)]


def staff():
    """One staff with stems and heads and staccato dots of 4 pixels, about half a millimetre."""
    page = np.full((500, 800), 255, np.uint8)
    for y in LINES:
        page[y:y + 2, 60:740] = 0
    for x, y in DOTS:
        cv2.ellipse(page, (x, 228), (8, 6), 0, 0, 360, 0, -1)
        page[190:228, x + 7:x + 9] = 0
        page[y:y + 4, x:x + 4] = 0
    return page


def bitonal_pdf(page):
    ok, data = cv2.imencode(".png", page, [cv2.IMWRITE_PNG_BILEVEL, 1])
    assert ok
    pdf = fitz.open()
    pdf.new_page(width=page.shape[1] * 72 / 200, height=page.shape[0] * 72 / 200).insert_image(pdf[0].rect, stream=data.tobytes())
    return pdf


class ScanCleanupTests(unittest.TestCase):
    def assertNotesStay(self, cleaned):
        for x, y in DOTS:
            self.assertLess(cleaned[y:y + 4, x:x + 4].min(), 130, (x, y))
            self.assertLess(cleaned[228, x], 60)
        for y in LINES:
            self.assertLess(np.median(cleaned[y:y + 2, 60:740].min(axis=0)), 110, y)

    def test_drops_lonely_specks_and_keeps_dots(self):
        page = staff()
        for x in range(100, 700, 50):
            page[420:423, x:x + 3] = 0
        cleaned, stained = clean_scan(page, (800, 500))
        self.assertNotesStay(cleaned)
        self.assertGreater(cleaned[410:430].min(), 250)
        self.assertEqual(stained, 0)

    def test_fades_dense_noise_without_losing_the_notes_in_it(self):
        page = staff()
        noise = np.random.default_rng(1).random(page.shape) < 0.12
        noise[:, 400:] = False
        page[noise] = 0
        cleaned, stained = clean_scan(page, (800, 500))
        self.assertNotesStay(cleaned)
        before, after = (float((255 - image[300:480, 60:340]).mean()) for image in (page, cleaned))
        self.assertLess(after, before / 3)
        self.assertGreater(stained, STAINED)

    def test_only_black_and_white_scans_are_changed_and_only_if_wanted(self):
        page = staff()
        page[420:423, 300:303] = 0

        def finished(pdf, **options):
            path = self.enterContext(TemporaryDirectory()) + "/scan.pdf"
            pdf.save(path)
            data, _ = process_pdf_document_pct(path, output_format="As cropped", auto_deskew_after=False,
                                               auto_contrast=False, jpeg_quality=95, **options)
            with fitz.open(stream=data, filetype="pdf") as result:
                pix = result[0].get_pixmap(dpi=200, colorspace=fitz.csGRAY)
                return np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width)[412:432, 290:315].min()

        self.assertLess(finished(bitonal_pdf(page)), 120)
        self.assertGreater(finished(bitonal_pdf(page), clean_scans=True), 240)
        gray = page.copy()
        gray[0, 0] = 200
        pdf = fitz.open()
        pdf.new_page(width=288, height=180).insert_image(fitz.Rect(0, 0, 288, 180), stream=cv2.imencode(".png", gray)[1].tobytes())
        self.assertLess(finished(pdf, clean_scans=True), 120)
