"""Small, generated books. No scans or instrument parts from real publications."""
import unittest
from unittest.mock import patch

import pymupdf as fitz

from core.piece_split import BookPage, BookSplit, suggest_boundary


def sheet(document, heading="", second="", lyrics=False):
    page = document.new_page(width=400, height=540)
    if heading:
        page.insert_text((90, 40), heading, fontsize=18)
    for y in (70, 120, 170, 300, 350, 400):
        for line in range(5):
            page.draw_line((35, y + line * 5), (360, y + line * 5), width=0.8)
    if second:
        page.insert_text((90, 255), second, fontsize=18)
    if lyrics:
        page.insert_text((50, 201), "Zum neuen Morgen singen wir", fontsize=9)
    return page


class PieceSplitTests(unittest.TestCase):
    def test_scanned_sheet_between_two_digital_pages(self):
        with fitz.open() as source, fitz.open() as book:
            sheet(book, "Sommermorgen")
            image = sheet(source, "Winterabend", "Fruehlingslied").get_pixmap(dpi=216, colorspace=fitz.csGRAY)
            page = book.new_page(width=400, height=540)
            page.insert_image(page.rect, pixmap=image)
            sheet(book)
            pages = [suggest_boundary(page, i == 0) for i, page in enumerate(book)]
        self.assertEqual([p.start for p in pages], [True, True, False])
        self.assertIsNone(pages[0].cut)
        self.assertTrue(190 < pages[1].cut * 5.4 < 240)
        self.assertIsNone(pages[2].cut)
        self.assertEqual([g["pages"] for g in BookSplit(revision="1", pages=pages).groups(None)], [[0], [1], [2, 3]])

    def test_lyrics_touching_previous_staff_do_not_start_a_piece(self):
        with fitz.open() as doc:
            page = sheet(doc, "Sternennacht", lyrics=True)
            self.assertIsNone(suggest_boundary(page).cut)

    def test_book_size_and_coverage_with_continuation_and_two_splits(self):
        pages = [BookPage(start=True) for _ in range(26)]
        pages[5].start = False
        pages[12].cut, pages[-1].cut = 35, 44
        groups = BookSplit(revision="1", pages=pages).groups(None)
        self.assertEqual(len(groups), 27)
        self.assertEqual(groups[4]["pages"], [4, 5])
        self.assertEqual([i for g in groups for i in g["pages"]], list(range(28)))

    def test_digital_headings_work_without_tesseract(self):
        with fitz.open() as doc, patch("core.piece_split.pytesseract.image_to_data") as ocr:
            page = sheet(doc, "Morning Sun", "Evening Wind")
            self.assertIsNotNone(suggest_boundary(page).cut)
            ocr.assert_not_called()
