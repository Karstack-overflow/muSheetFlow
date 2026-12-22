import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import fitz
from fastapi.testclient import TestClient

import api
from core.project_files import split_source_marker


class ProjectPagesTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.project = Path(directory.name) / "Suite"
        self.project.mkdir()
        patcher = patch.object(api, "UPLOAD_DIR", directory.name)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.client = TestClient(api.app)
        self.make_pdf("a.pdf", (300, 400), (400, 300))
        self.make_pdf("set.pdf", (300, 400))
        marker = split_source_marker(self.project, "set.pdf")
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.touch()

    def make_pdf(self, name, *sizes):
        with fitz.open() as pdf:
            for width, height in sizes:
                pdf.new_page(width=width, height=height)
            pdf.save(self.project / name)

    def pages(self, query=""):
        return [(p["filename"], p["page"], p["half"]) for p in self.client.get(f"/projects/Suite/pages{query}").json()]

    def test_lists_the_pages_a_job_reads(self):
        self.assertEqual(self.pages(), [("a.pdf", 0, None), ("a.pdf", 1, None)])
        self.assertEqual(self.pages("?do_split=true"), [("a.pdf", 0, None), ("a.pdf", 1, 0), ("a.pdf", 1, 1)])
        # After a quarter turn the upright page is the wide one.
        self.assertEqual(self.pages("?do_split=true&base_rotation=90"),
                         [("a.pdf", 0, 0), ("a.pdf", 0, 1), ("a.pdf", 1, None)])

    def test_renders_a_rotated_page_and_half(self):
        def ratio(query):
            image = fitz.Pixmap(self.client.get(f"/projects/Suite/files/a.pdf/pages/0?{query}").content)
            return image.width / image.height
        self.assertAlmostEqual(ratio(""), 3 / 4, places=1)
        self.assertAlmostEqual(ratio("base_rotation=90"), 4 / 3, places=1)
        self.assertAlmostEqual(ratio("base_rotation=90&half=1"), 2 / 3, places=1)
        self.assertEqual(self.client.get("/projects/Suite/files/a.pdf/pages/2").status_code, 404)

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
