"""Only synthetic PDFs: what a repeated run of a project keeps and what it computes again."""
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import pymupdf as fitz
from fastapi.testclient import TestClient

import api
import api_jobs

HORN = {"instrument": "Horn", "voice": "1", "key": "F", "clef": ""}


class AutomaticProcessingTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.project = Path(directory.name) / "uploads" / "Suite"
        self.exports = Path(directory.name) / "exports"
        self.project.mkdir(parents=True)
        self.exports.mkdir()
        self.jobs = {}
        for module in (api, api_jobs):
            for name, value in (("UPLOAD_DIR", str(self.project.parent)), ("OUTPUT_DIR", str(self.exports)),
                                ("jobs_db", self.jobs)):
                patcher = patch.object(module, name, value)
                patcher.start()
                self.addCleanup(patcher.stop)
        self.client = TestClient(api.app)
        for name in ("a.pdf", "b.pdf"):
            self.write(name, name)
        self.assign("a.pdf")

    def write(self, name, text):
        with fitz.open() as pdf:
            pdf.new_page(width=300, height=400).insert_text((30, 200), text)
            pdf.save(self.project / name)

    def assign(self, name, **changes):
        response = self.client.put(f"/projects/Suite/files/{name}/assignment", json={**HORN, **changes})
        self.assertEqual(response.status_code, 200, response.text)

    def run_job(self, **settings):
        """Start a run and return its results and the PDFs drawn again."""
        from core import processor
        drawn = []
        original = processor.process_pdf_document_pct

        def draw(path, **options):
            drawn.append(Path(path).name)
            return original(path, **options)

        body = {"crop": {"x": 0, "y": 0, "width": 100, "height": 100}, "auto_deskew": False, "auto_enhance": False,
                "automatic": True, **settings}
        with patch.object(processor, "process_pdf_document_pct", draw):
            self.job_id = self.client.post("/projects/Suite/export", json=body).json()["job_id"]
        self.assertEqual(self.jobs[self.job_id]["status"], "awaiting_assignment", self.jobs[self.job_id].get("error"))
        results = {part["original_filename"]: part for part in self.client.get(f"/jobs/{self.job_id}/results").json()}
        return results, sorted(drawn)

    def outdated(self):
        return self.client.get("/projects/Suite/processing").json()["outdated_files"]

    def test_a_review_change_retires_the_zip_until_it_is_rebuilt(self):
        self.assign("b.pdf", voice="4")
        results, _ = self.run_job()
        base = f"/jobs/{self.job_id}"
        rows = list(results.values())

        def finalize():
            payload = {"assignments": {r["temp_file"]: r for r in rows if not r.get("excluded")}}
            preview = self.client.post(base + "/export-preview", json=payload).json()
            payload["preview_id"] = preview["preview_id"]
            self.assertEqual(self.client.post(base + "/finalize", json=payload).status_code, 200)

        def save():
            self.assertEqual(self.client.post(base + "/results", json=rows).status_code, 200)

        finalize()
        original = self.client.get(base + "/download").content
        results["a.pdf"]["reviewed"] = True
        save()
        self.assertEqual(self.client.get(base + "/download").status_code, 200)
        results["a.pdf"]["voice"] = "2"
        save()
        self.jobs.clear()
        api_jobs.load_jobs()
        self.assertTrue(self.client.get(base).json()["zip_outdated"])
        self.assertEqual(self.client.get(base + "/download").status_code, 409)
        self.assertEqual(self.client.get(base + "/download?previous=true").content, original)
        finalize()
        self.assertFalse(self.client.get(base).json().get("zip_outdated"))
        self.assertEqual(self.client.get(base + "/download").status_code, 200)
        results["b.pdf"]["excluded"] = True
        save()
        self.assertEqual(self.client.get(base + "/download").status_code, 409)

    def test_a_newer_project_assignment_survives_saving_a_stale_review(self):
        results, _ = self.run_job()
        self.assign("a.pdf", voice="3")
        results["a.pdf"].update(voice="2", reviewed=True)
        url = f"/jobs/{self.job_id}/results"
        self.assertEqual(self.client.post(url, json=list(results.values())).status_code, 200)
        self.assertEqual(self.outdated(), ["a.pdf"])
        self.assertEqual(api_jobs.load_confirmed_assignment(self.project, "a.pdf")["voice"], "3")

    def test_draws_only_what_changed(self):
        self.assertIsNone(self.client.get("/projects/Suite/processing").json()["job"])
        self.assertEqual(self.run_job()[1], ["a.pdf", "b.pdf"])
        self.assertEqual(self.outdated(), [])
        self.assign("a.pdf", voice="2")
        self.assertEqual(self.outdated(), ["a.pdf"])
        results, drawn = self.run_job()
        self.assertEqual(drawn, ["b.pdf"])  # Not confirmed, so its suggestion is made again.
        self.assertEqual(results["a.pdf"]["voice"], "2")
        self.assertTrue((self.exports / self.job_id / results["a.pdf"]["temp_file"]).is_file())
        self.write("a.pdf", "new pages")
        self.assign("a.pdf")
        self.assertIn("a.pdf", self.run_job()[1])
        self.assertIn("a.pdf", self.run_job(jpeg_quality=40)[1])

    def test_reviewed_parts_and_exclusions_survive_the_next_run(self):
        results, _ = self.run_job()
        results["b.pdf"].update(HORN, voice="3", reviewed=True)
        results["a.pdf"]["excluded"] = True
        url = f"/jobs/{self.job_id}/results"
        self.assertEqual(self.client.post(url, json=list(results.values())).status_code, 200)
        self.assertEqual(self.outdated(), [])
        results, drawn = self.run_job()
        self.assertEqual(drawn, [])
        self.assertEqual((results["b.pdf"]["voice"], results["b.pdf"]["assignment_source"]), ("3", "confirmed"))
        self.assertTrue(results["a.pdf"]["excluded"])

    def test_corrections_in_an_older_job_leave_the_project_alone(self):
        results, _ = self.run_job(automatic=False)
        old = self.job_id
        self.jobs[old]["created_at"] = "2000-01-01T00:00:00+00:00"
        self.run_job()
        results["a.pdf"].update(voice="9", reviewed=True)
        self.assertEqual(self.client.post(f"/jobs/{old}/results", json=list(results.values())).status_code, 200)
        record = json.loads((self.project / ".voice-assignments" / "a.pdf.json").read_text())
        self.assertEqual(record["assignment"], HORN)

    @patch("core.processor.add_heading_text", lambda *args: None)
    @patch("core.processor.extract_instrument_name_ocr", lambda *args, **kwargs: (HORN, ""))
    def test_kept_review_cannot_read_or_change_a_new_project_of_the_same_name(self):
        results, _ = self.run_job()
        old = self.job_id
        pdf = (self.project / "a.pdf").read_bytes()
        self.client.delete("/projects/Suite")
        self.client.post("/projects/", json={"name": "Suite"})
        self.client.put("/projects/Suite/settings", json={"title": "Other title"})
        (self.project / "a.pdf").write_bytes(pdf)
        self.assign("a.pdf", voice="2")
        defaults = self.client.get(f"/jobs/{old}/export-defaults").json()
        self.assertEqual(defaults["metadata"]["title"], "Suite")
        self.assertEqual(defaults["originals"], [])
        request = {"assignments": {results["a.pdf"]["temp_file"]: HORN}, "options": {"original_filename": "a.pdf"}}
        self.assertEqual(self.client.post(f"/jobs/{old}/export-preview", json=request).status_code, 422)
        results["a.pdf"].update(voice="3", reviewed=True, excluded=True)
        self.assertEqual(self.client.post(f"/jobs/{old}/results", json=list(results.values())).status_code, 200)
        current, drawn = self.run_job()
        self.assertEqual(drawn, ["a.pdf"])
        self.assertEqual(current["a.pdf"]["voice"], "2")
        self.assertFalse(current["a.pdf"].get("excluded"))
        self.assertIn(old, self.jobs)  # Not removed by the cleanup of automatic runs.

    def test_replaces_only_automatic_runs_without_a_zip(self):
        self.run_job(automatic=False)
        manual = self.job_id
        self.run_job()
        replaced = self.job_id
        self.run_job()
        with_zip = self.job_id
        self.jobs[with_zip].update(status="completed", result_file=f"export-{with_zip}.zip")
        self.run_job()
        self.assertEqual(set(self.jobs), {manual, with_zip, self.job_id})
        self.assertFalse((self.exports / replaced).exists())

    def test_automatic_cleanup_skips_a_job_with_a_zip_in_progress(self):
        from core.project_files import project_voice_lock

        self.assign("b.pdf")
        with patch("core.processor.add_heading_text"):
            self.run_job()
            old = self.job_id
            with project_voice_lock(self.exports / old, replacing=True):
                self.run_job()
        self.assertIn(old, self.jobs)
        self.assertTrue((self.exports / old / "results.json").exists())

    def test_automatic_start_joins_a_running_job(self):
        self.jobs["busy"] = {"id": "busy", "project": "Suite", "status": "processing"}
        response = self.client.post("/projects/Suite/export", json={"crop": {}, "automatic": True})
        self.assertEqual(response.json(), {"job_id": "busy"})

    def use_original_pages(self):
        """These checks exercise file identity and cache reuse, so skip rendering and OCR."""
        self.enterContext(patch.object(api_jobs.processor, "process_pdf_document_pct",
                                       side_effect=lambda path, **_: (Path(path).read_bytes(), None)))

    def test_review_requires_the_complete_set_of_matching_parts_before_confirming_any(self):
        self.use_original_pages()
        results, _ = self.run_job()
        url = f"/jobs/{self.job_id}/results"
        first = {**results["a.pdf"], "voice": "3", "reviewed": True}
        second = results["b.pdf"]
        for edits in (
            [first],
            [first, first],
            [first, {**second, "temp_file": "other.pdf"}],
            [{**first, "temp_file": second["temp_file"]}, {**second, "temp_file": first["temp_file"]}],
        ):
            with self.subTest(files=[edit["temp_file"] for edit in edits]):
                self.assertEqual(self.client.post(url, json=edits).status_code, 409)
                self.assertEqual(self.client.get(url).json(), list(results.values()))
                self.assertEqual(api_jobs.load_confirmed_assignment(self.project, "a.pdf"), HORN)

    def test_review_keeps_server_order_and_evidence_in_older_jobs(self):
        self.use_original_pages()
        results, _ = self.run_job()
        self.jobs[self.job_id].pop("part_files", None)
        url = f"/jobs/{self.job_id}/results"
        first, second = results.values()
        edits = [{**second, "assignment_source": "confirmed", "page_count": 20}, {**first, "excluded": True}]
        self.assertEqual(self.client.post(url, json=edits).status_code, 200)
        self.assertEqual(self.client.get(url).json(), [{**first, "excluded": True}, second])
        # The exclusion survives, but a legacy job has no independent record of the page files.
        current, drawn = self.run_job()
        self.assertEqual(drawn, ["a.pdf", "b.pdf"])
        self.assertTrue(current["a.pdf"]["excluded"])

    def test_repeated_run_redraws_pages_when_saved_file_links_do_not_match(self):
        self.use_original_pages()
        self.assign("b.pdf", voice="2")
        results, _ = self.run_job()
        first, second = results.values()
        first["temp_file"], second["temp_file"] = second["temp_file"], first["temp_file"]
        api_jobs.write_job_json(self.exports / self.job_id / "results.json", [first, second])
        self.assertEqual(self.run_job()[1], ["a.pdf", "b.pdf"])

    def test_never_reuses_a_link_in_place_of_a_generated_pdf(self):
        self.use_original_pages()
        results, _ = self.run_job()
        path = self.exports / self.job_id / results["a.pdf"]["temp_file"]
        path.unlink()
        path.symlink_to(self.project / "b.pdf")
        self.assertEqual(self.run_job()[1], ["a.pdf", "b.pdf"])


if __name__ == "__main__":
    unittest.main()
