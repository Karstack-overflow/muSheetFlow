import unittest

from PIL import Image, ImageOps

from core.processor import fit_to_page, page_format


class PageFormatTests(unittest.TestCase):
    def test_output_format_decides_the_size_of_the_page(self):
        image = Image.new("L", (900, 600))
        for output_format, size in (("A4 Portrait", (2480, 3507)), ("A4 Landscape", (3507, 2480)),
                                    ("A5 Portrait", (1748, 2480)), ("A5 Landscape", (2480, 1748)), ("As cropped", (900, 600)), ("As Cropped", (900, 600)), ("", (2480, 3507))):
            with self.subTest(output_format=output_format):
                self.assertEqual(fit_to_page(image, output_format).size, size)

    def test_notes_grow_and_shrink_on_the_page_without_losing_print(self):
        def print_size(image, percent):
            page = fit_to_page(image, "A4 Portrait", percent=percent)
            self.assertEqual(page.size, (2480, 3507))
            left, top, right, bottom = ImageOps.invert(page).point(lambda v: 255 if v > 128 else 0).getbbox()
            return right - left, bottom - top

        page = Image.new("L", (2480, 3507), "white")
        page.paste(0, (480, 700, 2000, 2800))  # Wide white margins
        width, height = print_size(page, 100)
        self.assertAlmostEqual(print_size(page, 50)[0], width / 2, delta=3)
        self.assertAlmostEqual(print_size(page, 120)[1], height * 1.2, delta=3)
        grown = print_size(page, 150)
        self.assertGreater(grown[0], width * 1.4)
        self.assertLess(grown[0], 2480)
        full = Image.new("L", (2480, 3507), "white")
        full.paste(0, (20, 20, 2460, 3487))
        self.assertEqual(print_size(full, 150), print_size(full, 100))
        aside = Image.new("L", (2480, 3507), "white")
        aside.paste(0, (20, 1000, 1500, 2000))  # Print near one edge
        self.assertEqual(print_size(aside, 150), print_size(aside, 100))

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
