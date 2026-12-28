"""Read tables of contents and compare them with pieces. All titles are made up."""
import unittest

from core.piece_list import match_list, parse_list


def numbers(text):
    return [(entry["number"], entry["title"]) for entry in parse_list(text)]


class PieceListTests(unittest.TestCase):
    def test_reads_the_usual_ways_to_write_a_list(self):
        expected = [("1", "Morgenmarsch"), ("2-3", "Alte Zeiten"), ("10c", "Abendlied")]
        for text in ("1 Morgenmarsch\n2 Alte Zeiten\n3 Alte Zeiten\n10c Abendlied",
                     "Nr. 1: Morgenmarsch\n2-3 - Alte Zeiten\n10c) Abendlied",
                     "Morgenmarsch ..... 1\nAlte Zeiten\t2/3\nAbendlied; 10c",
                     "Liste 2023\nStand: Mai 2023\nMorgenmarsch\n\n1\nAlte Zeiten\n2\nAlte Zeiten\n3\nAbendlied\n10c",
                     "1\nMorgenmarsch\n2\nAlte Zeiten\n3\nAlte Zeiten\n10c\nAbendlied"):
            with self.subTest(text):
                self.assertEqual(numbers(text), expected)

    def test_numbers_inside_titles_stay_there(self):
        self.assertEqual(numbers("Bergpolka 1   28\nHits der 80er   29\nWalzer Nr. 2   30"),
                         [("28", "Bergpolka 1"), ("29", "Hits der 80er"), ("30", "Walzer Nr. 2")])
        self.assertEqual(numbers("Bergpolka 1\n28\nBergpolka 1\n29\nTalwalzer\n30"),
                         [("28-29", "Bergpolka 1"), ("30", "Talwalzer")])

    def test_text_without_numbers_has_no_entries(self):
        self.assertEqual(numbers("Morgenmarsch\nAbendlied"), [])
        self.assertEqual(numbers(""), [])

    def test_finds_pieces_despite_misreadings_and_reports_the_rest(self):
        entries = parse_list("1 Grüße aus Hinterwald\n2 Bergler / Talwalzer\n3 Verschollene Polka")
        pieces = [{"filename": name + ".pdf", "names": names} for name, names in (
            ("a", ["Grub", "Gruße aus Hinterwald"]), ("b", ["Der Berglermarsch"]), ("c", ["Talwalzer"]),
            ("d", ["7 Talwalzer (2)"]), ("e", ["Winterabend"]))]
        found, unlisted = match_list(entries, pieces)
        self.assertEqual([[piece["filename"] for piece in entry["pieces"]] for entry in found],
                         [["a.pdf"], ["b.pdf", "c.pdf", "d.pdf"], []])
        self.assertEqual([piece["title"] for piece in found[1]["pieces"]], ["Bergler", "Talwalzer", "Talwalzer"])
        self.assertEqual(unlisted, ["e.pdf"])

    def test_similar_beginnings_are_not_the_same_piece(self):
        found, unlisted = match_list(parse_list("1 Gruß an Hinterwald"), [{"filename": "a.pdf", "names": ["Gruß an Vorderau"]}])
        self.assertEqual((found[0]["pieces"], unlisted), ([], ["a.pdf"]))
