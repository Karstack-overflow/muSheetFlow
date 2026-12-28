import unittest

import pymupdf as fitz

from core.piece_split import suggest_boundary
from core.title_search import find_titles, page_lines


def staves(page, *tops):
    for top in tops:
        for line in range(5):
            page.draw_line((40, top + 6 * line), (555, top + 6 * line), width=0.8)


class TitleSearchTests(unittest.TestCase):
    def find(self, line, title):
        return bool(find_titles([(line, 0.1)], [title]))

    def test_finds_misread_and_longer_lines(self):
        for line, title in (("11) Winter Eveming Song so quiet", "Winter Evening Song"), ("Birthday tune (Merry Morning)", "Merry Morning"),
                            ("‚Der Harbour", "Harbour / Riverside"), ("Bergland Musikanten", "Bergland-Musikanten-Marsch")):
            self.assertTrue(self.find(line, title), line)

    def test_general_words_and_short_titles_are_not_enough(self):
        for line, title in (("Marsch", "Bergland-Marsch"), ("Marsch", "Trauermarsch"), ("solo", "Solo"), ("Friedrich Sommer", "Kaiser Friedrich")):
            self.assertFalse(self.find(line, title), line)

    def test_a_listed_title_begins_a_piece_where_the_layout_does_not_show_it(self):
        with fitz.open() as pdf:
            page = pdf.new_page()
            staves(page, 100, 170, 240, 310, 380)
            page.insert_text((60, 304), "Quiet Harbour", fontsize=9)
            self.assertEqual(suggest_boundary(page).model_dump(), {"start": False, "cut": None})
            height = find_titles([("Quiet Harbour", 296 / page.rect.height)], ["Quiet Harbour"])[0]
            boundary = suggest_boundary(page, listed=[height])
            self.assertFalse(boundary.start)
            self.assertTrue(264 / page.rect.height * 100 < boundary.cut < height * 100, boundary)
            self.assertTrue(suggest_boundary(page, listed=[0.05]).start)

    def test_reads_scans_and_text_layers(self):
        with fitz.open() as pdf:
            page = pdf.new_page()
            page.insert_text((60, 60), "Quiet Harbour", fontsize=20)
            page.insert_text((60, 400), "Merry Morning", fontsize=16)
            with fitz.open() as scan:
                image = scan.new_page()
                image.insert_image(image.rect, pixmap=page.get_pixmap(dpi=200))
                for source in (page, image):
                    found = find_titles(page_lines(source), ["Merry Morning", "Lost March", "Quiet Harbour"])
                    self.assertEqual(sorted(found), [0, 2])
                    self.assertGreater(found[0], 0.4)


if __name__ == "__main__":
    unittest.main()
