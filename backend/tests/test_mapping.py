import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from core import mapping
from core.mapping import DEFAULT_MAPPING, load_mapping, save_mapping


def by_name(entries):
    return {entry["English"]: entry for entry in entries}


class MappingTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.file = Path(directory.name) / "instrument_mapping.json"
        patcher = patch.object(mapping, "MAPPING_FILE", str(self.file))
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_tenore_is_more_specific_than_flicorno(self):
        from core.part_labels import read_label

        self.assertEqual(read_label(["Flicorno Tenore 2"], "Deutsch", load_mapping()),
                         (("Tenorhorn", "2", ""), False))

    def test_remember_term_preserves_voice_key_and_translation(self):
        from core.part_labels import read_label

        mapping.add_instrument_term("Flicorno Locale", "Tenorhorn", "Deutsch")
        mapping.add_instrument_term("flicorno locale", "Tenorhorn", "Deutsch")
        self.assertEqual(read_label(["Flicorno Locale 3 in Bb"], "English", load_mapping()),
                         (("Tenorhorn", "3", "Bb"), False))
        self.assertEqual(mapping.standardize_name("Flicorno Locale 1")["instrument"], "Tenorhorn")
        self.assertEqual(self.file.read_text().lower().count("flicorno locale"), 1)
        before = self.file.read_bytes()
        for term in ("Horn", "Flicorno Locale 2", "abc, def", "Flicorno in F"):
            with self.assertRaises(ValueError):
                mapping.add_instrument_term(term, "Tuba", "Deutsch")
        self.assertEqual(self.file.read_bytes(), before)

    def test_without_a_saved_mapping_the_defaults_apply(self):
        self.assertEqual(len(load_mapping()), len(DEFAULT_MAPPING))

    def test_a_saved_list_gains_instruments_added_to_the_defaults_later(self):
        # A mapping saved before Bassposaune was a default, with an own term for Posaune.
        old = [dict(entry) for entry in DEFAULT_MAPPING if entry["English"] != "Bass Trombone"]
        for entry in old:
            if entry["English"] == "Trombone":
                entry["Term"] += ", zugposaune"
        self.file.write_text(json.dumps(old), encoding="utf-8")

        loaded = by_name(load_mapping())
        self.assertIn("Bass Trombone", loaded)
        self.assertIn("zugposaune", loaded["Trombone"]["Term"])
        self.assertEqual(len(loaded), len(DEFAULT_MAPPING))

    def test_saving_keeps_own_changes_and_deletions_only(self):
        entries = [dict(entry) for entry in load_mapping() if entry["English"] != "Tambourine"]
        for entry in entries:
            if entry["English"] == "Trombone":
                entry["Term"] += ", zugposaune"
        entries.append({"Term": "alphorn", "English": "Alphorn", "Deutsch": "Alphorn"})
        entries.append({"Term": "", "English": "", "Deutsch": ""})  # an empty new row
        save_mapping(entries)

        saved = json.loads(self.file.read_text(encoding="utf-8"))
        self.assertEqual(saved["version"], 2)
        self.assertEqual(sorted(e["English"] for e in saved["mapping"]), ["Alphorn", "Trombone"])
        self.assertEqual(saved["removed_defaults"], ["tambourine"])

        loaded = by_name(load_mapping())
        self.assertNotIn("Tambourine", loaded)
        self.assertIn("Alphorn", loaded)
        self.assertIn("zugposaune", loaded["Trombone"]["Term"])
        self.assertEqual(len(loaded), len(DEFAULT_MAPPING))

    def test_a_term_added_to_an_unchanged_default_reaches_the_saved_mapping(self):
        save_mapping(load_mapping())
        defaults = [dict(entry) for entry in DEFAULT_MAPPING]
        for entry in defaults:
            if entry["English"] == "Tuba":
                entry["Term"] += ", sousaphon"
        with patch.object(mapping, "DEFAULT_MAPPING", defaults):
            self.assertIn("sousaphon", by_name(load_mapping())["Tuba"]["Term"])

    def test_a_file_name_prefers_an_instrument_to_the_word_stimme(self):
        with patch.object(mapping, "load_mapping", lambda: DEFAULT_MAPPING):
            for name, instrument in (("2. Stimme Trompete in B", "Trompete"), ("2. Stimme in B", "Stimme")):
                self.assertEqual(mapping.standardize_name(name, "Deutsch")["instrument"], instrument)


if __name__ == "__main__":
    unittest.main()
