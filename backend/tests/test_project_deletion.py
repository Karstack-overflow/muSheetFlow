import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi.testclient import TestClient

import api
from core.project_files import project_voice_lock


class ProjectDeletionTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.uploads = Path(directory.name) / "uploads"
        self.exports = Path(directory.name) / "exports"
        self.jobs = {}
        for name, value in (("UPLOAD_DIR", self.uploads), ("OUTPUT_DIR", self.exports), ("jobs_db", self.jobs)):
            patcher = patch.object(api, name, value if name == "jobs_db" else str(value))
            patcher.start()
            self.addCleanup(patcher.stop)
        for job_id, project in (("one", "Suite"), ("two", "Suite"), ("other", "March")):
            (self.uploads / project).mkdir(parents=True, exist_ok=True)
            (self.exports / job_id).mkdir(parents=True)
            (self.exports / f"export-{job_id}.zip").write_bytes(b"zip")
            self.jobs[job_id] = {"id": job_id, "project": project, "status": "completed"}
        self.client = TestClient(api.app)

    def test_jobs_and_zips_stay_by_default(self):
        self.assertEqual(self.client.delete("/projects/Suite").status_code, 200)
        self.assertFalse((self.uploads / "Suite").exists())
        self.assertEqual(set(self.jobs), {"one", "two", "other"})
        self.assertTrue((self.exports / "export-one.zip").exists())

    def test_deletes_only_the_jobs_of_the_project_on_request(self):
        self.assertEqual(self.client.delete("/projects/Suite?delete_jobs=true").status_code, 200)
        self.assertEqual(set(self.jobs), {"other"})
        self.assertEqual({path.name for path in self.exports.iterdir()}, {"other", "export-other.zip"})
        self.assertTrue((self.uploads / "March").exists())

    def test_an_active_zip_blocks_deletion_before_any_file_is_removed(self):
        with project_voice_lock(self.exports / "two", replacing=True):
            for url in ("/jobs/two", "/projects/Suite", "/projects/Suite?delete_jobs=true"):
                self.assertEqual(self.client.delete(url).status_code, 409)
        self.assertTrue((self.uploads / "Suite").is_dir())
        for job in self.jobs:
            self.assertTrue((self.exports / job).is_dir())
            self.assertTrue((self.exports / f"export-{job}.zip").exists())
        self.assertEqual(self.client.delete("/jobs/two").status_code, 200)

    def test_keeps_everything_while_a_job_or_split_is_running(self):
        self.jobs["two"]["status"] = "processing"
        self.assertEqual(self.client.delete("/projects/Suite?delete_jobs=true").status_code, 409)
        self.jobs["two"]["status"] = "completed"
        with project_voice_lock(self.uploads / "Suite"):
            self.assertEqual(self.client.delete("/projects/Suite?delete_jobs=true").status_code, 409)
        self.assertTrue((self.uploads / "Suite").exists())
        self.assertEqual(set(self.jobs), {"one", "two", "other"})


if __name__ == "__main__":
    unittest.main()
