"""Pages without color are processed as grayscale images and must look the same as before."""
import io
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np
import pymupdf as fitz
from PIL import Image, ImageDraw

from core import processor


def _write_pdf(path, paper):
    page = Image.new("RGB", (620, 877), paper)
    draw = ImageDraw.Draw(page)
    draw.text((60, 40), "Trompete 1 in B", fill=(20, 20, 20), font_size=26)
    for staff in range(150, 800, 90):
        for line in range(5):
            draw.line((40, staff + 8 * line, 580, staff + 8 * line + 6), fill=(30, 30, 30), width=2)
    image = io.BytesIO()
    page.save(image, "PNG")
    with fitz.open() as doc:
        sheet = doc.new_page(width=298, height=421)
        sheet.insert_image(sheet.rect, stream=image.getvalue())
        doc.save(path)


def _process(path, **options):
    """The finished page and the first page before enhancement."""
    data, first_page = processor.process_pdf_document_pct(str(path), **options)
    with fitz.open(stream=data, filetype="pdf") as doc:
        image = doc.extract_image(doc[0].get_images()[0][0])
        return image["colorspace"], Image.open(io.BytesIO(image["image"])).convert("RGB"), doc[0].get_text(), first_page


class PageColorTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.pdf = Path(directory.name) / "part.pdf"

    def test_only_pages_without_color_become_grayscale(self):
        gray = Image.new("RGB", (30, 20), (200, 200, 200))
        self.assertEqual(processor.without_unused_color(gray).mode, "L")
        self.assertEqual(processor.without_unused_color(gray).convert("RGB").tobytes(), gray.tobytes())
        gray.putpixel((7, 3), (200, 200, 201))
        self.assertIs(processor.without_unused_color(gray), gray)

    def test_grayscale_processing_gives_the_same_page(self):
        _write_pdf(self.pdf, (235, 235, 235))
        for options in ({}, {"auto_tight_crop": True, "remove_white_pages": True, "output_format": "Automatic"},
                        {"base_rotation": 90, "do_split": True}, {"auto_contrast": False}):
            with self.subTest(options=options):
                colorspace, page, text, first = _process(self.pdf, **options)
                with patch.object(processor, "without_unused_color", lambda image: image):
                    expected_colorspace, expected, expected_text, expected_first = _process(self.pdf, **options)
                self.assertEqual(colorspace, expected_colorspace)
                self.assertTrue(np.array_equal(page, expected))
                self.assertEqual(text, expected_text)
                self.assertEqual((first.mode, first.tobytes()), (expected_first.mode, expected_first.tobytes()))

    def test_color_stays_without_contrast(self):
        _write_pdf(self.pdf, (250, 235, 200))
        colorspace, page, _, _ = _process(self.pdf, auto_contrast=False)
        self.assertEqual(colorspace, 3)
        red, _, blue = np.asarray(page).mean(axis=(0, 1))
        self.assertGreater(red, blue + 20)
