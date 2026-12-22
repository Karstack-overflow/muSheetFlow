import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi.testclient import TestClient

import api
from core import part_options
from core.clefs import CLEF_NAMES


class PartOptionsTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.file = Path(directory.name) / "part_options.json"
        patcher = patch.object(part_options, "OPTIONS_FILE", str(self.file))
        patcher.start()
        self.addCleanup(patcher.stop)
        self.client = TestClient(api.app)
        self.defaults = self.client.get("/part-options").json()

    def test_built_in_lists_name_the_clefs_the_analysis_reads(self):
        for language, names in CLEF_NAMES.items():
            offered = {clef[language] for clef in self.defaults["clefs"]}
            self.assertLessEqual(set(names.values()), offered)

    def test_saved_lists_are_returned_without_surrounding_spaces(self):
        options = {"keys": [" H ", "C"], "clefs": [{"Deutsch": "Sopranschlüssel ", "English": "Soprano Clef"}]}
        expected = {"keys": ["H", "C"], "clefs": [{"Deutsch": "Sopranschlüssel", "English": "Soprano Clef"}]}
        self.assertEqual(self.client.put("/part-options", json=options).json(), expected)
        self.assertEqual(self.client.get("/part-options").json(), expected)
        self.assertEqual(json.loads(self.file.read_text(encoding="utf-8")), expected)

    def test_rejects_empty_and_repeated_entries(self):
        clef = self.defaults["clefs"][0]
        for change in ({"keys": [" "]}, {"keys": ["Bb", "bb"]}, {"clefs": [clef, clef]},
                       {"clefs": [{**clef, "English": ""}]}):
            with self.subTest(change=change):
                self.assertEqual(self.client.put("/part-options", json={**self.defaults, **change}).status_code, 422)
        self.assertFalse(self.file.exists())

    def test_an_unreadable_file_falls_back_to_the_built_in_lists(self):
        self.file.write_text("{", encoding="utf-8")
        self.assertEqual(self.client.get("/part-options").json(), self.defaults)
