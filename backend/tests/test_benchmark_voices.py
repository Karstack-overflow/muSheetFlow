import unittest
from unittest.mock import patch

from benchmark_voices import benchmark


class BenchmarkTests(unittest.TestCase):
    def test_reports_groups_and_counts_pages_needing_correction(self):
        clarinet = {"instrument": "Clarinet", "voice": "2", "key": "Bb"}
        unknown = {"instrument": "Unknown_Instrument", "voice": "", "key": ""}
        groups = [
            {**clarinet, "pages": [0]},
            {**unknown, "pages": [1]},
            {**clarinet, "pages": [2]},
        ]
        expected = {"groups": [{**clarinet, "pages": [0, 1]}, {**clarinet, "pages": [2]}]}
        with patch("benchmark_voices.analyze_pdf_voices", return_value={"groups": groups, "page_count": 3}):
            report = benchmark("score.pdf", "English", expected)
            without_reference = benchmark("score.pdf", "English")
            with self.assertRaisesRegex(ValueError, "every page"):
                benchmark("score.pdf", "English", {"groups": groups[:1]})
        self.assertEqual(report["page_count"], 3)
        self.assertEqual(report["detected_parts"], [clarinet])
        self.assertEqual(report["groups"], groups)
        self.assertEqual(report["unknown_pages"], [1])
        self.assertTrue(report["potential_duplicates"])
        self.assertGreaterEqual(report["duration_seconds"], 0)
        self.assertEqual(report["manual_corrections"], 2)
        self.assertIsNone(without_reference["manual_corrections"])

    def test_open_cases_are_independent_of_reference_differences(self):
        part = dict(instrument="Trumpet", voice="1", key="Bb", clef="Treble Clef")
        groups = [
            dict(part, pages=[0, 1], review_reasons=["inferred_continuation"]),
            dict(part, pages=[2, 3], needs_review=True, copy={"number": 2}),
            dict(part, pages=[4], kind="cover", needs_review=True),
            dict(part, pages=[5], copy=None),
        ]
        expected = {"groups": groups[:-1] + [dict(groups[-1], clef="Bass Clef")]}
        with patch("benchmark_voices.analyze_pdf_voices", return_value={"groups": groups, "page_count": 6}):
            report = benchmark("score.pdf", "English", expected)
            self.assertEqual(report["review_pages"], [0, 1])
            self.assertEqual(report["review_group_count"], 1)
            self.assertEqual(report["manual_corrections"], 1)
            del expected["groups"][-1]["clef"]
            self.assertEqual(benchmark("score.pdf", "English", expected)["manual_corrections"], 0)
