"""Compare suggestions with the file name and with confirmed names. All titles and names are made up."""
import unittest
import unicodedata

from core.piece_checks import check_field, similar_name, title_in_filename
from core.title_recognition import Suggestion


class FileNameTests(unittest.TestCase):
    def assertSpelling(self, cases):
        for title, stem, expected in cases:
            with self.subTest(title=title, stem=stem):
                self.assertEqual(title_in_filename(title, stem), expected)

    def test_shows_lost_umlauts_in_the_case_of_the_page(self):
        self.assertSpelling([
            ("SCHONE GRUSSE", "Schöne Grüsse Trompete 1", "SCHÖNE GRÜSSE"),
            ("SCHONE GRUSSE", "03_schoene_gruesse_trp1", "SCHÖNE GRÜSSE"),
            ("Die kUhnen Männer", unicodedata.normalize("NFD", "die kühnen männer"), "Die kühnen Männer"),
            ("Mànner am See", "Männer am See", "Männer am See"),
            ("Uber den Hügel", "über den hügel", "Über den Hügel"),
        ])

    def test_shows_misread_letters_and_lost_spaces(self):
        self.assertSpelling([
            ("£inzug der Riesen", "Einzug der Riesen", "Einzug der Riesen"),
            ("Die fliegenden Histen", "12 Die fliegenden Kisten - Horn", "Die fliegenden Kisten"),
            ("ABENDTANZ", "Abend Tanz", "Abend Tanz"),
        ])

    def test_is_silent_if_the_file_name_says_the_same_less_or_something_else(self):
        self.assertSpelling([
            ("SCHÖNE GRÜSSE", "Schoene Gruesse", ""),
            ("Schöne Grüsse", "Schone Grusse", ""),
            ("GROSSE ZEIT", "Große Zeit", ""),
            ("Neue Heimat", "Neue Heimat (2)", ""),
            ("Abend Tanz", "AbendTanz", ""),
            ("Die lange Reise nach Hinterwald", "Die lange Reise", ""),
            ("Winterabend", "Scan_20240512", ""),
            ("Trio", "Tria", ""),  # Too short to tell.
        ])


class ConfirmedNameTests(unittest.TestCase):
    NAMES = ("Jiří Vzorek", "Karl Beispiel", "Rosa Feldmann")

    def test_finds_the_name_that_was_misread(self):
        for name, expected in (("Jiri Vzorek", "Jiří Vzorek"), ("‚Jiri Vzorek, op. 6", "Jiří Vzorek"),
                               ("Karl Beispiei", "Karl Beispiel"), ("Karl Beispiel", ""), ("Karla Muster", ""), ("", "")):
            with self.subTest(name):
                self.assertEqual(similar_name(name, self.NAMES), expected)


class CheckTests(unittest.TestCase):
    def test_only_doubts_and_never_replaces_or_fills_a_field(self):
        sure = Suggestion(value="SCHONE ZEIT", status="sure", reasons=["largest_line"])
        found = check_field("title", sure, "Schöne Zeit", ())
        self.assertEqual((found.value, found.status, found.reasons, found.alternative),
                         ("SCHONE ZEIT", "unsure", ["filename_differs"], "SCHÖNE ZEIT"))
        self.assertEqual(check_field("title", sure, "Schone Zeit", ()), sure)  # It does not confirm either.
        empty = Suggestion(reasons=["no_line"])
        offered = check_field("title", empty, "Schöne Zeit (2)", ())  # To choose, but not entered.
        self.assertEqual((offered.value, offered.status, offered.alternative), ("", "empty", "Schöne Zeit"))
        for scanner in ("Scan_0012", "IMG 2041", "20240512", "Seite 3"):
            self.assertEqual(check_field("title", empty, scanner, ()), empty)
        self.assertEqual(check_field("composer", Suggestion(), "x", ("Karl Beispiel",)), Suggestion())

    def test_keeps_earlier_doubts(self):
        unsure = Suggestion(value="Jiri Vzorek", status="unsure", reasons=["only_position"])
        found = check_field("composer", unsure, "x", ("Jiří Vzorek",))
        self.assertEqual((found.reasons, found.alternative), (["only_position", "similar_name"], "Jiří Vzorek"))


if __name__ == "__main__":
    unittest.main()
