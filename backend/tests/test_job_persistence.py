import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import api_jobs


class JobPersistenceTests(unittest.TestCase):
    def test_recovers_result_for_review_and_marks_truly_interrupted_job(self):
        with TemporaryDirectory() as directory, patch.object(api_jobs, "OUTPUT_DIR", directory), patch.object(api_jobs, "jobs_db", {}):
            for name in ("ready", "interrupted"):
                api_jobs.jobs_db[name] = {"status": "pending", "id": name}
                api_jobs.save_job_meta(name)
            api_jobs.write_job_json(Path(directory) / "ready" / "results.json", [{"instrument": "Klarinette"}])
            api_jobs.jobs_db.clear()
            api_jobs.load_jobs()
            self.assertEqual(api_jobs.jobs_db["ready"]["status"], "awaiting_assignment")
            self.assertEqual(api_jobs.jobs_db["interrupted"]["status"], "failed")
            api_jobs.jobs_db.clear()
            api_jobs.load_jobs()
            self.assertEqual(api_jobs.jobs_db["ready"]["status"], "awaiting_assignment")

    def test_worker_saves_review_status_and_progress(self):
        with TemporaryDirectory() as directory, patch.object(api_jobs, "OUTPUT_DIR", directory), patch.object(api_jobs, "UPLOAD_DIR", directory), patch.object(api_jobs, "jobs_db", {}):
            project = Path(directory) / "scores"
            project.mkdir()
            (project / "part.pdf").touch()
            api_jobs.jobs_db["job"] = {"status": "pending"}
            part = {"instrument": "Horn", "original_filename": "part.pdf", "temp_file": "generated.pdf"}
            with patch.object(api_jobs, "_process_single_file", return_value=part):
                api_jobs.background_export_task("job", "scores", api_jobs.ExportJobRequest(crop={}))
            api_jobs.jobs_db.clear()
            api_jobs.load_jobs()
            self.assertEqual(api_jobs.jobs_db["job"]["status"], "awaiting_assignment")
            self.assertEqual(api_jobs.jobs_db["job"]["part_files"], {"part.pdf": "generated.pdf"})
            self.assertEqual(api_jobs.jobs_db["job"]["progress"], 1)
