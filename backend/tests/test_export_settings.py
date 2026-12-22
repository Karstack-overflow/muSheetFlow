import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi.testclient import TestClient

import api
from core import export_settings

SETTINGS = {
    "filename_template": "{title} - {instrument} {voice}.pdf",
    "folder_template": "{register}",
    "default_register": "9 Sonstige",
    "registers": {"Flöte": "1 Flöte-Oboe", "Posaune": "5 Tiefes Blech"},
}


class ExportSettingsTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.file = Path(directory.name) / "export_settings.json"
        patcher = patch.object(export_settings, "SETTINGS_FILE", str(self.file))
        patcher.start()
        self.addCleanup(patcher.stop)
        self.client = TestClient(api.app)

    def test_nothing_saved_returns_null(self):
        response = self.client.get("/export-settings")
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.json())

    def test_saved_settings_are_returned_in_the_settings_file_format(self):
        self.assertEqual(self.client.put("/export-settings", json=SETTINGS).status_code, 200)
        self.assertEqual(self.client.get("/export-settings").json(), SETTINGS)
        saved = json.loads(self.file.read_text(encoding="utf-8"))
        self.assertEqual(saved, {"type": "musheetflow-export-settings", "version": 1, **SETTINGS})
        self.assertFalse(self.file.with_suffix(".json.tmp").exists())

    def test_a_downloaded_settings_file_placed_in_the_data_directory_is_used(self):
        self.file.write_text(json.dumps({"type": "musheetflow-export-settings", "version": 1, **SETTINGS}),
                             encoding="utf-8")
        self.assertEqual(self.client.get("/export-settings").json(), SETTINGS)

    def test_rejects_mappings_the_dialog_cannot_show(self):
        for registers in ({"Flöte": ""}, {"A = B": "1"}, {"Horn": "4\nHorn"}, {"Horn": "4", "horn ": "5"}):
            with self.subTest(registers=registers):
                response = self.client.put("/export-settings", json={**SETTINGS, "registers": registers})
                self.assertEqual(response.status_code, 422)
        self.assertFalse(self.file.exists())

    def test_rejects_templates_no_zip_could_use(self):
        for template in ("", "{unknown}", "{title", "a/{register}"):
            for field in ("filename_template", "folder_template"):
                with self.subTest(template=template, field=field):
                    response = self.client.put("/export-settings", json={**SETTINGS, field: template})
                    self.assertEqual(response.status_code, 422)
                    self.assertIsInstance(response.json()["detail"], str)
        self.assertFalse(self.file.exists())

    def test_unreadable_or_foreign_files_count_as_not_saved(self):
        for content in ("{", json.dumps({"type": "other", "version": 1, **SETTINGS}), "[]"):
            with self.subTest(content=content):
                self.file.write_text(content, encoding="utf-8")
                self.assertIsNone(self.client.get("/export-settings").json())


if __name__ == "__main__":
    unittest.main()
