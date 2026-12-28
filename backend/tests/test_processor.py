import unittest

from PIL import Image

from core.processor import fit_to_page, page_format


class PageFormatTests(unittest.TestCase):
    def test_output_format_decides_the_size_of_the_page(self):
        image = Image.new("L", (900, 600))
        for output_format, size in (("A4 Portrait", (2480, 3507)), ("A4 Landscape", (3507, 2480)),
                                    ("A5 Portrait", (1748, 2480)), ("A5 Landscape", (2480, 1748)), ("As cropped", (900, 600)), ("As Cropped", (900, 600)), ("", (2480, 3507))):
            with self.subTest(output_format=output_format):
                self.assertEqual(fit_to_page(image, output_format).size, size)

    def test_paper_without_orientation_follows_each_page(self):
        for output_format, prepared, size in (("A5", (900, 600), (2480, 1748)), ("A5", (600, 900), (1748, 2480)),
                                              ("A4", (900, 600), (3507, 2480)), ("A4", (600, 900), (2480, 3507))):
            with self.subTest(output_format=output_format, prepared=prepared):
                # A tight crop may turn the shape of the image, not the page.
                self.assertEqual(fit_to_page(Image.new("L", (500, 500)), output_format, prepared).size, size)

    def test_automatic_format_follows_the_prepared_page(self):
        for name, page, paper in (
            ("A3 sheet", (297, 420), (297, 420)), ("half of an A3 sheet", (210, 297), (210, 297)),
            ("half of an A4 sheet", (210, 148.5), (148, 210)), ("A5 crop in steps of half a percent", (148.1, 209.4), (148, 210)),
            ("A4 without its margins", (180, 260), (210, 297)), ("concert format", (229, 305), (210, 297)),
            ("B4", (250, 353), (210, 297)), ("march card", (148, 105), (105, 148)), ("scan without a size", (875, 1237), (210, 297)),
        ):
            with self.subTest(name):
                self.assertEqual(page_format(*page), paper)
        half = Image.new("L", (2480, 1754))
        self.assertEqual(fit_to_page(half, "Automatic").size, (2480, 1748))
        # Removing empty margins enlarges the notes instead of shrinking the page.
        self.assertEqual(fit_to_page(half.crop((0, 0, 600, 1000)), "Automatic", half.size).size, (2480, 1748))
