import unittest
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from core.header_lines import Line
from core.mapping import DEFAULT_MAPPING
from core.pdf_preparation import PageRule, Preparation
from core.title_recognition import FIELDS, Suggestion, _agree, _Reader, is_tempo, split_roles, suggest_piece
from synthetic_pieces import PART, piece, right, scanned, title


class TitleRecognitionTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / "piece.pdf"
        mapping = patch("core.title_recognition.load_mapping", return_value=DEFAULT_MAPPING)
        mapping.start()
        self.addCleanup(mapping.stop)

    def suggest(self, document, preparation=None):
        self.path.unlink(missing_ok=True)
        document.save(self.path)
        return suggest_piece(self.path, preparation)

    def values(self, document, preparation=None):
        suggestion = self.suggest(document, preparation)
        return tuple(getattr(suggestion, name).value for name in FIELDS)

    def test_reads_title_composer_and_arranger_from_the_text_layer(self):
        for name, texts, expected in (
            ("position only", [PART, title("Abendglanz am See"), ("center", 74, 12, "tiro", "Marsch"),
                               right("Hans Musterlein", 88), ("left", 105, 11, "tibo", "Marschtempo")],
             ("Abendglanz am See", "Hans Musterlein", "")),
            ("roles", [PART, title("Der alte Müller"), right("Musik: Karl Beispiel", 75),
                       right("Arr.: Peter Probst", 88), ("left", 75, 10, "tiro", "Text: Anna Dichter")],
             ("Der alte Müller", "Karl Beispiel", "Peter Probst")),
            ("both roles in one line", [PART, title("Sternenflug"),
                                        ("center", 80, 10, "tiro", "Komp. J. Bachmeier / Bearb. L. van Osten")],
             ("Sternenflug", "J. Bachmeier", "L. van Osten")),
            ("one person for all", [PART, title("Lange Nacht"), right("Musik / Text & Arr.: Bergbuben Quintett")],
             ("Lange Nacht", "Bergbuben Quintett", "Bergbuben Quintett")),
            ("text and music", [("left", 90, 12, "helv", "Flügelhorn 2"), title("Heimat im Tal"),
                                ("center", 74, 10, "tiro", "Text und Musik: Rosa Feldmann")],
             ("Heimat im Tal", "Rosa Feldmann", "")),
            ("by below the title", [PART, title("Kleine Bergmusik"), ("center", 76, 12, "tiit", "von Fritz Hollerbusch")],
             ("Kleine Bergmusik", "Fritz Hollerbusch", "")),
            ("English", [("left", 40, 12, "helv", "Trumpet 1"), title("Winds of the Valley"),
                         right("Music by John Sampleton", 75), right("Arranged by Mary Testwood", 88)],
             ("Winds of the Valley", "John Sampleton", "Mary Testwood")),
            ("name below the role", [PART, title("Lichterkette"), right("Musik von", 68), right("Berta Lampe", 80)],
             ("Lichterkette", "Berta Lampe", "")),
            ("march by", [PART, title("Hoch die Tannen Marsch von W. Schilder", 16)],
             ("Hoch die Tannen", "W. Schilder", "")),
            ("by as part of the title", [PART, title("Von Tal zu Tal"), right("Lena Hügel")],
             ("Von Tal zu Tal", "Lena Hügel", "")),
            ("part in larger print", [title("Trompete 1", 28, 40), title("Morgen im Moor", 18, 75), right("Emil Grundner", 95)],
             ("Morgen im Moor", "Emil Grundner", "")),
            ("tempo in larger print", [PART, title("Leise Wellen", 15), ("left", 90, 20, "tibo", "Andante")],
             ("Leise Wellen", "", "")),
            ("instrument in the title", [PART, title("Trompeten-Echo im Wald"), right("Willi Schaller")],
             ("Trompeten-Echo im Wald", "Willi Schaller", "")),
            ("number", [("left", 25, 14, "tibo", "Nr. 27"), PART, title("Unter Birken"), right("K. Astner")],
             ("Unter Birken", "K. Astner", "")),
            ("spaced letters", [PART, title("W A L D  U N D  W I E S E", 20), right("Ernst Obst")],
             ("WALD UND WIESE", "Ernst Obst", "")),
            ("two lines after a number", [PART, title("Nr. 2 Marsch der langen", 22, 45), title("Reise", 22, 70), right("Ida Kurz", 95)],
             ("Marsch der langen Reise", "Ida Kurz", "")),
            ("a second line like a part", [PART, title("Marsch König Friedrich des", 22, 45), title("Großen", 22, 70)],
             ("Marsch König Friedrich des Großen", "", "")),
            ("two lines", [PART, title("Die lange Reise nach", 22, 45), title("Hinterwaldhausen", 22, 70), right("Ida Kurz", 95)],
             ("Die lange Reise nach Hinterwaldhausen", "Ida Kurz", "")),
        ):
            with self.subTest(name):
                self.assertEqual(self.values(piece(*texts)), expected)

    def test_leaves_fields_empty_without_evidence(self):
        suggestion = self.suggest(piece(PART, ("left", 80, 11, "tibo", "Allegro moderato"),
                                        ("center", 95, 8, "helv", "© Musikverlag Beispiel GmbH")))
        for name in FIELDS:
            self.assertEqual((getattr(suggestion, name).value, getattr(suggestion, name).status), ("", "empty"))
        self.assertEqual(suggestion.title.reasons, ["no_line"])

    def test_an_arranger_is_not_the_composer(self):
        suggestion = self.suggest(piece(PART, title("Tanz der Funken"), right("Arr. Paul Neuwirt")))
        self.assertEqual((suggestion.composer.value, suggestion.arranger.value), ("", "Paul Neuwirt"))

    def test_tells_stated_names_from_mere_positions(self):
        stated = self.suggest(piece(PART, title("Rosenduft"), right("Musik: Theo Garten")))
        placed = self.suggest(piece(PART, title("Rosenduft"), right("Theo Garten")))
        dated = self.suggest(piece(PART, title("Rosenduft"), right("Theo Garten (1825-1899)")))
        self.assertEqual((stated.composer.status, stated.composer.reasons), ("sure", ["stated"]))
        self.assertEqual((placed.composer.status, placed.composer.reasons), ("unsure", ["only_position"]))
        self.assertEqual((dated.composer.value, dated.composer.status), ("Theo Garten", "sure"))
        several = self.suggest(piece(PART, title("Kirschkern"), right("Ernst Obst", 75), right("Kurt Kern", 88)))
        self.assertEqual((several.composer.value, several.composer.reasons), ("Ernst Obst", ["several_names"]))

    def test_metadata_of_programs_and_owners_is_no_title_or_composer(self):
        for metadata in ({"title": "Scan_20240512", "author": "Canon iR-ADV"},
                         {"title": "Microsoft Word - Dokument1", "author": "Erika Besitzer"},
                         {"title": "piece", "author": "Erika Besitzer"}):
            with self.subTest(metadata):
                empty = self.suggest(piece(PART, ("left", 90, 11, "tibo", "Allegro"), metadata=metadata))
                self.assertEqual((empty.title.value, empty.composer.value), ("", ""))

    def test_metadata_confirms_or_questions_the_page(self):
        for value, status, reason in (("Goldener Herbst Bariton", "sure", "metadata_agrees"),
                                      ("Sommerlust", "unsure", "metadata_differs")):
            with self.subTest(value):
                found = self.suggest(piece(PART, title("Goldener Herbst"), metadata={"title": value})).title
                self.assertEqual((found.value, found.status, found.reasons), ("Goldener Herbst", status, [reason]))
        self.assertEqual(found.alternative, "Sommerlust")
        alone = self.suggest(piece(PART, ("left", 90, 11, "tibo", "Allegro"), metadata={"title": "Sommerlust"})).title
        self.assertEqual((alone.value, alone.status, alone.reasons), ("Sommerlust", "unsure", ["metadata_only"]))

    def test_reads_scans_by_ocr(self):
        for texts, expected in (
            ([PART, title("Winterabend"), right("Komp.: Otto Schnee", 75), right("Arr.: Peter Probst", 90)],
             ("Winterabend", "Otto Schnee", "Peter Probst")),
            ([PART, title("Winds of the Valley"), right("John Sampleton")], ("Winds of the Valley", "John Sampleton", "")),
        ):
            with self.subTest(expected):
                self.assertEqual(self.values(scanned(piece(*texts))), expected)
        empty = self.suggest(scanned(piece(PART, ("left", 90, 11, "tibo", "Allegro moderato"))))
        self.assertEqual(empty.title.status, "empty")

    def test_reads_a_sheet_scanned_sideways(self):
        document = scanned(piece(PART, title("Winterabend"), right("Komp.: Otto Schnee")), turn=1)
        self.assertEqual(self.values(document), ("Winterabend", "Otto Schnee", ""))

    def test_reads_the_first_page_as_it_is_prepared(self):
        sideways = piece(PART, title("Winterabend"), right("Komp.: Otto Schnee"))
        sideways[0].set_rotation(270)
        with patch("core.header_lines._ocr", side_effect=AssertionError("The text layer is enough")):
            turned = Preparation(standard=PageRule(), exceptions={0: PageRule(rotation=90)})
            self.assertEqual(self.values(sideways, turned), ("Winterabend", "Otto Schnee", ""))
            trimmed = Preparation(standard=PageRule(margins={"top": 4, "right": 3}))
            document = piece(("left", 5, 20, "tibo", "Vereinsarchiv Muster"), PART, title("Winterabend"))
            self.assertEqual(self.values(document, trimmed), ("Winterabend", "", ""))

    def test_does_not_change_the_pdf(self):
        piece(PART, title("Winterabend"), pages=2).save(self.path)
        before = sha256(self.path.read_bytes()).hexdigest()
        suggest_piece(self.path, Preparation(standard=PageRule(rotation=90)))
        self.assertEqual(sha256(self.path.read_bytes()).hexdigest(), before)

    def test_two_readings_must_agree_to_be_sure(self):
        sure = Suggestion(value="Müller", status="sure", reasons=["largest_line"])
        self.assertEqual(_agree(sure, sure), sure)
        self.assertEqual(_agree(sure, Suggestion()).status, "unsure")
        plain = Suggestion(value="Muller", status="sure")
        for pair in ((sure, plain), (plain, sure)):
            merged = _agree(*pair)
            self.assertEqual((merged.value, merged.status, merged.alternative), ("Müller", "unsure", "Muller"))
        self.assertIsNone(_agree(sure, Suggestion(value="Meier", status="sure")))

    def test_badly_read_lines_are_unsure_or_left_out(self):
        reader = _Reader(DEFAULT_MAPPING)
        for confidence, value, status in ((95, "Winterabend", "sure"), (75, "Winterabend", "unsure"), (50, "", "empty")):
            with self.subTest(confidence):
                found, _ = reader.title([Line("Winterabend", 0.3, 0.05, 0.7, 0.08, 0.03, confidence)])
                self.assertEqual((found.value, found.status), (value, status))

    def test_a_digit_inside_a_word_is_a_misreading(self):
        reader = _Reader(DEFAULT_MAPPING)
        for text, status in (("Wo 5ind die Sterne", "unsure"), ("Die grosse 80er Nacht", "sure"), ("Sommer 2000", "sure")):
            with self.subTest(text):
                self.assertEqual(reader.title([Line(text, 0.3, 0.05, 0.7, 0.08, 0.03)])[0].status, status)

    def test_recognizes_roles_parts_and_tempo(self):
        reader = _Reader(DEFAULT_MAPPING)
        self.assertEqual(split_roles("J. Muster, Arr.: K. Beispiel"), ("J. Muster", [({"arrangement"}, "K. Beispiel")]))
        self.assertEqual(split_roles("Arrangement der Sterne")[1], [])
        for text in ("1. Trompete in B", "Tenorhorn 2", "Bass in C", "Euph.", "Baritontuba"):
            self.assertTrue(reader.is_part(text), text)
        for text in ("Trompeten-Echo", "Winterabend"):
            self.assertFalse(reader.is_part(text), text)
        for text in ("Allegro moderato", "Andante L 76", "♩ = 120"):
            self.assertTrue(is_tempo(text), text)
        self.assertFalse(is_tempo("Sehr nah bei dir"))


if __name__ == "__main__":
    unittest.main()
