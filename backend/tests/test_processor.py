import unittest

from PIL import Image

from core.processor import fit_to_page


class PageFormatTests(unittest.TestCase):
    def test_output_format_decides_the_size_of_the_page(self):
        image = Image.new("L", (900, 600))
        for output_format, size in (("A4 Portrait", (2480, 3507)), ("A4 Landscape", (3507, 2480)),
                                    ("As cropped", (900, 600)), ("As Cropped", (900, 600)), ("", (2480, 3507))):
            with self.subTest(output_format=output_format):
                self.assertEqual(fit_to_page(image, output_format).size, size)
