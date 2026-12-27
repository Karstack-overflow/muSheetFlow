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

    def test_reads_wind_and_percussion_headings_without_losing_compound_names(self):
        self.assertLabels([
            (["Bassflügelhorn"], ("Bassflügelhorn", "", "")),
            (["Basstrompete B"], ("Basstrompete", "", "Bb")),
            (["Bass Trumpet II in Bb"], ("Basstrompete", "2", "Bb")),
            (["Althorn in Es"], ("Althorn", "", "Eb")),
            (["Hautbois II"], ("Oboe", "2", "")),
            (["Trompette basse en Sib"], ("Basstrompete", "", "Bb")),
            (["Caisse claire"], ("Kleine Trommel", "", "")),
            (["Grancassa"], ("Grosse Trommel", "", "")),
            (["Tamburo piccolo"], ("Kleine Trommel", "", "")),
            (["Lyra"], ("Lyra", "", "")),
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

    # Several headings below follow the test cases of https://github.com/DominikBritz/Notenwart.
    def test_does_not_mistake_a_word_of_another_instrument(self):
        self.assertLabels([
            (["Bass Drum"], ("Grosse Trommel", "", "")),
            (["Tenor Horn 1"], ("Tenorhorn", "1", "")),
            (["String Bass"], ("Kontrabass", "", "")),
            (["Bass Guitar"], ("E-Bass", "", "")),
            (["Basses"], ("Tuba", "", "")),
            (["Bass in Es"], ("Tuba", "", "Eb")),
            (["English Horn"], None),
            (["Alto Flute"], None),
            (["Contrabass Clarinet"], None),
            (["Bass Saxophone"], None),
        ])
        for ignore in (frozenset(), frozenset({"english"})):
            self.assertEqual(read_label(["Oboe 2", "English Horn"], "Deutsch", DEFAULT_MAPPING, ignore),
                             (("Oboe", "2", ""), True))
        # Also when a saved mapping has no term for the drum.
        rows = [entry for entry in DEFAULT_MAPPING if entry["English"] != "Bass Drum"]
        self.assertIsNone(read_label(["Bass Drum"], "Deutsch", rows))
        rows = DEFAULT_MAPPING + [{"Term": "english horn", "English": "English Horn", "Deutsch": "Englischhorn"}]
        self.assertEqual(part_label(["English Horn 1"], "Deutsch", rows), ("Englischhorn", "1", ""))

    def test_reads_numbers_keys_and_clefs_glued_to_the_label(self):
        for lines, label in (
            (["3.4. Horn in F Polka"], ("Horn", "3+4", "F")),
            (["Musik: A. Muster Klarinette 3in.B Arrang"], ("Klarinette", "3", "Bb")),
            (["Flote2"], ("Flöte", "2", "")),
            (["Musik: A. Muster Tuba1u.2 Arrang"], ("Tuba", "1+2", "")),
            (["Solo-Tromp. (B)"], ("Trompete", "", "Bb")),
            (["Baritone B.C."], ("Bariton", "", "")),
            (["Baritone T.C."], ("Bariton", "", "")),
            (["Klarinette 1 in B. C. Muster"], ("Klarinette", "1", "Bb")),
            (["2. Posaune in C Bass Clef"], ("Posaune", "2", "C")),
            (["Trompete 1 in B 2 Märsche"], ("Trompete", "1", "Bb")),
            (["F Horn Melody 1"], ("Horn", "1", "F")),
        ):
            with self.subTest(lines=lines):
                self.assertEqual(read_label(lines, "Deutsch", DEFAULT_MAPPING), (label, False))

    def test_reads_roman_numerals_glued_to_the_key(self):
        for lines, label, doubtful in (
            (["Trompete IB"], ("Trompete", "1", "Bb"), False),
            (["Horn IVF"], ("Horn", "4", "F"), False),
            (["Klarinette II B"], ("Klarinette", "2", "Bb"), False),
            (["Klarinette HB"], ("Klarinette", "2", "Bb"), True),
            (["Klarinette DI B"], ("Klarinette", "3", "Bb"), True),
            (["Horn IMI F"], ("Horn", "3", "F"), True),
            (["Corno IH Es"], ("Horn", "3", "Eb"), True),
            (["Posaune HI C2:"], ("Posaune", "3", "C"), True),
            (["Posaune II C 9:"], ("Posaune", "2", "C"), False),
            (["Posaune Ill"], ("Posaune", "3", ""), True),
            (["Horn l'in Es"], ("Horn", "1", "Eb"), True),
            (["Tenorhom 1B"], ("Tenorhorn", "1", "Bb"), False),
            (["ist Alto Saxophone in Eb"], ("Altsaxophon", "1", "Eb"), False),
            # Neither a dynamic mark nor a composer is a number and a key.
            (["Horn mf"], ("Horn", "", ""), False),
            (["Clarinetto di Sib"], ("Klarinette", "", "Bb"), False),
            (["Flute 1 C. Composer"], ("Flöte", "1", ""), False),
        ):
            with self.subTest(lines=lines):
                self.assertEqual(read_label(lines, "Deutsch", DEFAULT_MAPPING), (label, doubtful))
        self.assertLabels([
            (["Saxophon Baryton Es"], ("Baritonsaxophon", "", "Eb")),
            (["Saxophon Tenor B"], ("Tenorsaxophon", "", "Bb")),
            (["Piston in Es"], ("Kornett", "", "Eb")),
        ])

    def test_flags_a_second_part_number_and_a_score_note_without_parenthesis(self):
        for lines, label, doubtful in (
            (["2. Horn 1"], ("Horn", "1+2", ""), True),
            (["2. Horn 2"], ("Horn", "2", ""), False),
            (["Flügelhorn 1 in B Direktion)"], ("Flügelhorn", "1", "Bb"), False),
        ):
            with self.subTest(lines=lines):
                self.assertEqual(read_label(lines, "Deutsch", DEFAULT_MAPPING), (label, doubtful))

    def test_reads_parts_of_flexible_editions(self):
        for lines, label, doubtful in (
            (["1. Stimme (B)", "Lied am Bach"], ("Stimme", "1", "Bb"), False),
            (["Quintett + 3. Stimme in Bb", "Tenorhorn, Tenorsaxophon 1,", "Posaune 1"],
             ("Stimme", "3", "Bb"), False),
            (["Begleitung 1, 2 in C", "Bariton, Posaune"], ("Begleitung", "1+2", "C"), False),
            # Next to one instrument the word only repeats the number.
            (["Flügelhorn 2. Stimme in B"], ("Flügelhorn", "2", ""), False),
            (["Flügelhorn", "2. Stimme in B"], ("Flügelhorn", "", ""), True),
        ):
            with self.subTest(lines=lines):
                self.assertEqual(read_label(lines, "Deutsch", DEFAULT_MAPPING), (label, doubtful))
        self.assertLabels([(["Stimmen der Heimat"], None), (["2. Stimme"], None)])

    def test_a_drum_part_may_list_its_instruments(self):
        self.assertLabels([
            (["Schlagzeug", "Kleine Trommel", "Becken"], ("Schlagzeug", "", "")),
            (["Mallet Percussion 1", "Percussion 1"], ("Percussion", "1", "")),
            (["Mallet Percussion 1"], ("Mallets", "1", "")),
            (["2. Gr. Trommel"], ("Grosse Trommel", "2", "")),
            (["Percussion 2", "Snare Drum", "Bass Drum"], ("Percussion", "2", "")),
            # Two drum parts of the same rhythm must not pass for copies of one print.
            (["Kleine Trommel"], ("Kleine Trommel", "", "")),
            (["Große Trommel"], ("Grosse Trommel", "", "")),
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
