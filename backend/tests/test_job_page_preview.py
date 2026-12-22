import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import fitz
from fastapi.testclient import TestClient

import api


class JobPagePreviewTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        job = Path(directory.name) / "job"
        job.mkdir()
        with fitz.open() as pdf:
            pdf.new_page(width=300, height=400)
            pdf.new_page(width=400, height=300)
            pdf.save(job / "part.pdf")
        (job / "results.json").write_text("[]", encoding="utf-8")
        for name, value in (("OUTPUT_DIR", directory.name), ("jobs_db", {"job": {"id": "job"}})):
            patcher = patch.object(api, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.client = TestClient(api.app)

    def test_renders_every_page_of_a_part(self):
        for page, size in ((0, (1350, 1800)), (1, (1800, 1350))):
            response = self.client.get(f"/jobs/job/files/part.pdf/pages/{page}")
            self.assertEqual(response.headers["content-type"], "image/jpeg")
            image = fitz.Pixmap(response.content)
            self.assertEqual((image.width, image.height), size)

    def test_rejects_unknown_jobs_files_and_pages(self):
        for path in ("job/files/part.pdf/pages/2", "job/files/part.pdf/pages/-1", "job/files/other.pdf/pages/0",
                     "job/files/results.json/pages/0", "other/files/part.pdf/pages/0"):
            with self.subTest(path=path):
                self.assertEqual(self.client.get(f"/jobs/{path}").status_code, 404)


if __name__ == "__main__":
    unittest.main()
