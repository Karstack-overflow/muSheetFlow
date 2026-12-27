import random
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import pymupdf as fitz

from core.mapping import DEFAULT_MAPPING
from core.part_labels import part_label
from core.voice_split import _header_identity, analyze_pdf_voices


class VoiceAnalysisTests(unittest.TestCase):
    def test_recognizes_localized_headings_and_rejects_ambiguous_text(self):
        for text, label in (
            ("Cl. 2 in B♭", ("Clarinet", "2", "Bb")),
            ("Clarinetto II", ("Clarinet", "2", "")),
            ("Clarinette 3 en Sib", ("Clarinet", "3", "Bb")),
            ("F Horn 1", ("Horn", "1", "F")),
            ("Klarinette 1", ("Clarinet", "1", "")),
            ("Flute / Piccolo", None),
        ):
            with self.subTest(text=text):
                self.assertEqual(part_label([text], "English", DEFAULT_MAPPING), label)

    def test_explicit_doublings_are_suggestions_for_review(self):
        for heading, expected in (
            ("Flöte-Piccolo C", ("Flute + Piccolo", "", "C")),
            ("Flauto I / Piccolo", ("Flute + Piccolo", "1", "")),
            ("Tenorhorn 3 / Bariton", ("Tenorhorn + Baritone", "3", "")),
        ):
            with self.subTest(heading=heading):
                self.assertEqual(_header_identity(heading, "English", DEFAULT_MAPPING), ("part", expected, True))
        for heading in ("Flute I / Piccolo II", "Flute / Oboe", "Tenorhorn in B / Bariton in C"):
            self.assertEqual(_header_identity(heading, "English", DEFAULT_MAPPING)[0], "unknown")

    def test_incomplete_low_brass_headings_stay_open_without_inventing_a_key(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "synthetic.pdf"
            with fitz.open() as pdf:
                for heading in ("Althorn mer Es", "Bassflügelhorn", "Basstrompete B"):
                    pdf.new_page().insert_text((45, 50), heading)
                pdf.save(path)
            groups = analyze_pdf_voices(str(path), target_language="Deutsch", include_thumbnails=False)["groups"]
            self.assertEqual([g["key"] for g in groups], ["", "", "Bb"])
            for group in groups[:2]:
                self.assertTrue(group["needs_review"])
                self.assertIn("key_missing", group["review_reasons"])
            self.assertNotIn("key_missing", groups[2]["review_reasons"])

    def test_groups_numbered_continuations_and_finds_only_matching_copies(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "synthetic.pdf"
            rows = [
                ("Cover page", "Demo"),
                ("Full Score", "Conductor"),
                ("Clarinet 2 in Bb\nPage 1/2", "Music A"),
                ("Page 2/2", "Music B"),
                ("Clarinet 2 in Bb\nPage 1/2", "Music A"),
                ("Page 2/2", "Music B"),
                ("Clarinet 2 in Bb\nPage 1/1", "Different music"),
                ("Unexpected heading\nPage 2/2", "Ambiguous"),
                ("Instrument list\nFlute", "Contents"),
                ("Advertisement", "Back matter"),
                ("Flute 1", "Digital"),
            ]
            with fitz.open() as pdf:
                for heading, music in rows:
                    page = pdf.new_page()
                    page.insert_text((50, 50), heading, fontsize=16)
                    page.insert_text((50, 200), music)
                page = pdf.new_page()
                pixmap = pdf[10].get_pixmap(dpi=60)
                page.insert_image(page.rect, pixmap=pixmap)
                pdf.save(path)
            with patch("core.voice_split._ocr_margin", return_value=("Trompette 3 en Sib",) * 2) as ocr:
                result = analyze_pdf_voices(str(path), "English", include_thumbnails=False)
                ocr.assert_called_once()

        groups = result["groups"]
        self.assertEqual([g["pages"] for g in groups],
                         [[0], [1], [2, 3], [4, 5], [6], [7], [8], [9], [10], [11]])
        self.assertEqual([g["kind"] for g in groups],
                         ["cover", "score", "part", "part", "part", "unknown",
                          "instrument_list", "advertisement", "part", "part"])
        self.assertTrue(groups[5]["needs_review"])
        self.assertIn("unknown_part", groups[5]["review_reasons"])
        self.assertEqual(groups[-1]["instrument"], "Trumpet")
        self.assertEqual(groups[-1]["voice"], "3")
        self.assertEqual(result["duplicate_candidates"],
                         [{"groups": [2, 3], "reason": "identical_rendering"}])

    def test_does_not_merge_same_label_without_continuation_evidence(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "two-versions.pdf"
            with fitz.open() as pdf:
                for version in range(2):
                    page = pdf.new_page()
                    page.insert_text((50, 50), "Flute 1")
                    # Different music under the same label.
                    notes = random.Random(version)
                    shape = page.new_shape()
                    for _ in range(300):
                        shape.draw_circle((notes.uniform(60, 540), notes.uniform(150, 780)), 4)
                    shape.finish(fill=(0, 0, 0), color=None)
                    shape.commit()
                pdf.save(path)
            result = analyze_pdf_voices(str(path), "English", include_thumbnails=False)
        self.assertEqual([g["pages"] for g in result["groups"]], [[0], [1]])
        self.assertTrue(result["groups"][1]["needs_review"])
        self.assertFalse(result["duplicate_candidates"])
