import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi.testclient import TestClient

import api


class ProjectSettingsTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.project = Path(directory.name) / "Suite"
        self.project.mkdir()
        patcher = patch.object(api, "UPLOAD_DIR", directory.name)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.client = TestClient(api.app)

    def test_whole_page_is_kept_unless_the_user_cropped(self):
        def crop():
            settings = self.client.get("/projects/Suite/settings").json()
            return tuple(settings[f"crop_{side}"] for side in "xywh")
        path = self.project / "settings.json"
        self.assertEqual(crop(), (0, 0, 100, 100))
        path.write_text(json.dumps({"crop_x": 5.0, "crop_y": 5.0, "crop_w": 90.0, "crop_h": 90.0}))
        self.assertEqual(crop(), (0, 0, 100, 100))
        path.write_text(json.dumps({"crop_x": 5.0, "crop_y": 3.0, "crop_w": 90.0, "crop_h": 90.0}))
        self.assertEqual(crop(), (5, 3, 90, 90))


if __name__ == "__main__":
    unittest.main()
