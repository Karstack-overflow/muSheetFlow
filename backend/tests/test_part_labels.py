"""Read part labels from header lines as real headings and typical OCR output show them."""
import unittest

from core.mapping import DEFAULT_MAPPING
from core.part_labels import part_label, read_label


class PartLabelTests(unittest.TestCase):
    def assertLabels(self, cases, language="Deutsch"):
        for lines, label in cases:
            with self.subTest(lines=lines):
                self.assertEqual(part_label(lines, language, DEFAULT_MAPPING), label)

    def test_finds_label_among_title_tempo_and_composer(self):
        self.assertLabels([
            (["HARBOUR PARADE Flute 1 Swing A. Composer"], ("Flöte", "1", "")),
            (["1. Flöte Die fröhlichen Musikanten"], ("Flöte", "1", "")),
            (["Gala am Hafen", "Bb Clarinet 2", "Musik: A. Muster"], ("Klarinette", "2", "Bb")),
            (["Cl. 2 in B♭"], ("Klarinette", "2", "Bb")),
            (["Bass Clarinet"], ("Bassklarinette", "", "")),
            (["E-Baß"], ("E-Bass", "", "")),
            (["Baß in Es"], ("Tuba", "", "Eb")),
            (["2. Altsax."], ("Altsaxophon", "2", "")),
            (["Full Score", "Flute 1"], ("Partitur", "", "")),
        ])

    def test_reads_combined_parts_and_alternatives_in_parentheses(self):
        self.assertLabels([
            (["Horn F I & III"], ("Horn", "1+3", "F")),
            (["Oboe I u. II"], ("Oboe", "1+2", "")),
            (["Bb Bass 2 (2. Tuba in Bb)"], ("Tuba", "2", "Bb")),
            (["Bb Baritone 1 (1. Tenorhorn in Bb)"], ("Bariton", "1", "Bb")),
        ])

    def test_a_bass_clef_read_as_nine_is_no_part_number(self):
        for lines, label, doubtful in (
            (["TUBA in Bb 9:"], ("Tuba", "", "Bb"), False),
            (["2nd TROMBONE in C 9:"], ("Posaune", "2", "C"), False),
            (["Horn 4+9"], ("Horn", "4", ""), True),
            (["Horn in F 4+9"], ("Horn", "4", "F"), True),
        ):
            with self.subTest(lines=lines):
                self.assertEqual(read_label(lines, "Deutsch", DEFAULT_MAPPING), (label, doubtful))

    def test_corrects_typical_ocr_errors(self):
        self.assertLabels([
            (["2. Posaunein8b"], ("Posaune", "2", "Bb")),
            (["1.Tubainc"], ("Tuba", "1", "C")),
            (["1. Flügelhom"], ("Flügelhorn", "1", "")),
            (["Kierinette in Es"], ("Klarinette", "", "Eb")),
            (["Horn FI & III"], ("Horn", "1+3", "F")),
        ])

    def test_reads_ordinals_plurals_and_numbers_before_the_instrument(self):
        self.assertLabels([
            (["1st Bb CLARINETS"], ("Klarinette", "1", "Bb")),
            (["FLUTES"], ("Flöte", "", "")),
            (["Eb ALTO SAXOPHONES"], ("Altsaxophon", "", "Eb")),
            (["Bb SOPRANO SAXOPHONE"], ("Sopransaxophon", "", "Bb")),
            (["Posaunen 1/2"], ("Posaune", "1+2", "")),
            (["1/2. Horn in F"], ("Horn", "1+2", "F")),
            (["2./3. Tenorhorn in B"], ("Tenorhorn", "2+3", "Bb")),
            (["B-Klarinette 1"], ("Klarinette", "1", "Bb")),
        ])

    def test_reads_flat_glyphs_and_glued_characters(self):
        self.assertLabels([
            (["1. Klarinette in Be"], ("Klarinette", "1", "Bb")),
            (["Altsaxophon in E>"], ("Altsaxophon", "", "Eb")),
            (["2.ALT-SAXOPHON ın Es"], ("Altsaxophon", "2", "Eb")),
            (["1B-KLARINETTE"], ("Klarinette", "1", "Bb")),
            (["ITROMPETE in B"], ("Trompete", "1", "Bb")),
            (["1. BaB in C"], ("Tuba", "1", "C")),
            (["2. Fiöte"], ("Flöte", "2", "")),
        ])

    def test_skips_copyright_lines_and_title_words(self):
        self.assertLabels([
            (["© Edition Hohner", "2. Trompete in B"], ("Trompete", "2", "Bb")),
            (["Copyright by Musikverlag Posaune"], None),
        ])
        lines = ["Trompeten Echo", "1. Klarinette in B"]
        self.assertIsNone(read_label(lines, "Deutsch", DEFAULT_MAPPING))
        self.assertEqual(
            read_label(lines, "Deutsch", DEFAULT_MAPPING, ignore=frozenset({"trompeten"})),
            (("Klarinette", "1", "Bb"), False),
        )

    def test_rejects_noise_credits_and_ambiguous_lines(self):
        self.assertLabels([
            (["~ =- f p"], None),
            (["ha AN COR YS a"], None),
            (["Flute / Piccolo"], None),
            (["Tamburin", "Becken"], None),
            (["Piano", "Keyboard Arr.: A. Muster"], ("Klavier", "", "")),
        ])

    def test_marks_guessed_or_contradicting_part_numbers_as_doubtful(self):
        for lines, label, doubtful in (
            (["Trompete Lin 8"], ("Trompete", "1", "Bb"), True),
            (["Hörner I u. I in Es"], ("Horn", "1", "Eb"), True),
            (["Klarinette ul in B"], ("Klarinette", "", "Bb"), True),
            (["Oboe Iu. IT", "Oboe Iu.I"], ("Oboe", "1+2", ""), True),
            (["Posaune 1", "Posaune 2"], ("Posaune", "1+2", ""), True),
            (["Trompete I in B", "Trompete in B"], ("Trompete", "1", "Bb"), False),
            (["L FLUGELHORN in Bb"], ("Flügelhorn", "1", "Bb"), True),
            (["9 /4 HORN"], ("Horn", "4", ""), True),
        ):
            with self.subTest(lines=lines):
                self.assertEqual(read_label(lines, "Deutsch", DEFAULT_MAPPING), (label, doubtful))


if __name__ == "__main__":
    unittest.main()
