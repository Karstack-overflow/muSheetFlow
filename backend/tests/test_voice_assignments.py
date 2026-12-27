"""Confirmed split-dialog assignments must reach the job, the preview and the ZIP."""
import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import unittest
from datetime import datetime
from unittest.mock import patch
from uuid import uuid4
from zipfile import ZipFile

import pymupdf as fitz
from fastapi.testclient import TestClient

import api
import api_jobs
import core.processor
from core.project_files import project_voice_lock
from core.voice_assignments import load_confirmed_assignment, load_voice_record
from core.voice_split import split_pdf_by_groups

# Every OCR call in these tests returns this deliberately wrong suggestion.
WRONG_OCR = ({"instrument": "Trompete", "voice": "3", "key": "C"}, "Trompete 3 in C")
CROP = {"x": 0, "y": 0, "width": 100, "height": 100}


def make_score(path, headers):
    with fitz.open() as pdf:
        for header in headers:
            page = pdf.new_page()
            page.insert_text((72, 60), header, fontsize=18)
            page.insert_text((72, 400), "synthetic notes")
        pdf.set_metadata({"title": "Synthetische Serenade", "author": "Test Composer"})
        pdf.save(path)


class SplitSidecarTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name)
        self.source = self.dir / "set.pdf"
        make_score(self.source, ["Horn 1 in F", "Horn 1 in F", "Flöte", "Unbekannt"])

    def test_keeps_assignment_per_generated_file_including_empty_fields(self):
        created = split_pdf_by_groups(str(self.source), [
            {"name": "Horn 1 F", "pages": [0], "assignment": {"instrument": "Horn", "voice": "1", "key": "F", "clef": ""}},
            # Same name, different content and a different confirmed voice.
            {"name": "Horn 1 F", "pages": [1], "assignment": {"instrument": "Horn", "voice": "2", "key": "F", "clef": ""}},
            # Intentionally empty voice and key must stay empty.
            {"name": "Flöte", "pages": [2], "assignment": {"instrument": "Flöte", "voice": "", "key": "", "clef": "Violin"}},
        ], str(self.dir), self.source.name)

        self.assertEqual(created, ["set_Horn 1 F.pdf", "set_Horn 1 F (2).pdf", "set_Flöte.pdf"])
        self.assertEqual(load_confirmed_assignment(self.dir, created[0])["voice"], "1")
        self.assertEqual(load_confirmed_assignment(self.dir, created[1])["voice"], "2")
        self.assertEqual(load_confirmed_assignment(self.dir, created[2]),
                         {"instrument": "Flöte", "voice": "", "key": "", "clef": "Violin"})

    def test_name_only_or_unknown_instrument_is_not_a_confirmation(self):
        created = split_pdf_by_groups(str(self.source), [
            {"name": "Horn 1 F", "pages": [0]},
            {"name": "Unknown", "pages": [3], "assignment": {"instrument": "Unknown_Instrument", "voice": "1"}},
            {"name": "Leer", "pages": [2], "assignment": {"instrument": "  "}},
        ], str(self.dir), self.source.name)
        for filename in created:
            self.assertIsNone(load_confirmed_assignment(self.dir, filename))
        self.assertEqual(load_voice_record(self.dir, created[0])["source"], "set.pdf")
        self.assertIsNone(load_voice_record(self.dir, created[0])["assignment"])

    def test_replaced_file_with_same_name_loses_confirmation(self):
        [created] = split_pdf_by_groups(str(self.source), [
            {"name": "Flöte", "pages": [2], "assignment": {"instrument": "Flöte"}},
        ], str(self.dir), self.source.name)
        make_score(self.dir / created, ["Oboe"])
        self.assertIsNone(load_confirmed_assignment(self.dir, created))


class ConfirmedAssignmentFlowTests(unittest.TestCase):
    """Run the regular API flow on synthetic PDFs with OCR stubbed to a wrong answer."""

    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        uploads, exports = root / "uploads", root / "exports"
        uploads.mkdir()
        exports.mkdir()
        for target in (
            patch.object(api, "UPLOAD_DIR", str(uploads)), patch.object(api, "OUTPUT_DIR", str(exports)),
            patch.object(api_jobs, "UPLOAD_DIR", str(uploads)), patch.object(api_jobs, "OUTPUT_DIR", str(exports)),
            patch.dict(api_jobs.jobs_db, clear=True),
            patch.object(core.processor, "extract_instrument_name_ocr", return_value=WRONG_OCR),
        ):
            target.start()
            self.addCleanup(target.stop)
        self.exports = exports
        self.project = uploads / "Serenade"
        self.client = TestClient(api.app)
        self.client.post("/projects/", json={"name": "Serenade"})

    def upload(self, filename, headers):
        path = self.project.parent / f"_{filename}"
        make_score(path, headers)
        with path.open("rb") as stream:
            response = self.client.post("/projects/Serenade/upload", files={"files": (filename, stream, "application/pdf")})
        self.assertEqual(response.status_code, 200, response.text)

    def run_job(self):
        response = self.client.post("/projects/Serenade/export", json={"crop": CROP, "auto_deskew": False, "auto_enhance": False})
        job_id = response.json()["job_id"]
        self.assertEqual(api_jobs.jobs_db[job_id]["status"], "awaiting_assignment")
        results = self.client.get(f"/jobs/{job_id}/results").json()
        return job_id, {r["original_filename"]: r for r in results}

    def finalize(self, job_id, results):
        assignments = {r["temp_file"]: {f: r.get(f, "") for f in ("instrument", "voice", "key", "clef")}
                       for r in results.values()}
        request = {"assignments": assignments, "options": {}}
        preview = self.client.post(f"/jobs/{job_id}/export-preview", json=request).json()
        response = self.client.post(f"/jobs/{job_id}/finalize", json={**request, "preview_id": preview["preview_id"]})
        self.assertEqual(response.status_code, 200, response.text)
        with ZipFile(self.exports / response.json()["file"]) as archive:
            self.assertEqual(self.client.get(f"/jobs/{job_id}/download").content, (self.exports / response.json()["file"]).read_bytes())
            return [v["path"] for v in preview["manifest"]["voices"]], archive.namelist(), json.loads(archive.read("manifest.json"))

    def test_parts_keep_the_order_of_the_score_and_the_zip_gets_the_name_of_the_project(self):
        self.upload("set.pdf", ["Trumpet 1", "Trumpet 1", "Clarinet 1"])
        path = "/projects/Serenade/files/set.pdf"
        revision = self.client.get(f"{path}/preparation").json()["revision"]
        groups = [{"name": "Trumpet 1", "pages": [0, 1]}, {"name": "Clarinet 1", "pages": [2]}]
        response = self.client.post(f"{path}/split-voices", json={"groups": groups, "source_revision": revision})
        self.assertEqual(response.status_code, 200, response.text)
        files = {file["filename"]: file for file in self.client.get("/projects/Serenade/files").json()}
        self.assertEqual({name: (file["page_count"], file["source_pages"]) for name, file in files.items()}, {
            "set.pdf": (3, None), "set_Trumpet 1.pdf": (2, [0, 1]), "set_Clarinet 1.pdf": (1, [2])})
        job_id, results = self.run_job()
        self.assertEqual(list(results), ["set_Trumpet 1.pdf", "set_Clarinet 1.pdf"])
        self.assertEqual(self.client.get(f"/jobs/{job_id}/download").status_code, 404)
        self.finalize(job_id, results)
        self.assertIn('"Serenade.zip"', self.client.get(f"/jobs/{job_id}/download").headers["content-disposition"])

    def test_single_pdf_download_uses_canonical_key(self):
        self.upload("set.pdf", ["Clarinet 1"])
        job_id, results = self.run_job()
        for key, suffix in [("B", "%20Bb"), ("B♭", "%20Bb"), ("", ""), ("A", "%20A")]:
            with self.subTest(key=key):
                response = self.client.get(f"/jobs/{job_id}/download_single", params={
                    "temp_file": results["set.pdf"]["temp_file"], "instrument": "Clarinet 1", "key": key,
                })
                self.assertEqual(response.status_code, 200)
                self.assertTrue(response.headers["content-disposition"].endswith(f"Clarinet%201{suffix}.pdf"))

    def test_voice_analysis_progress_is_available_while_running_and_cleared_afterwards(self):
        self.upload("set.pdf", ["Horn 1", "Horn 2"])
        path = "/projects/Serenade/files/set.pdf"
        progress_id = uuid4()
        progress_url = f"{path}/voice-analysis-progress/{progress_id}"
        reported = Event()
        finish = Event()
        self.assertIsNone(self.client.get(progress_url).json())

        def pause_analysis(_path, target_language, report):
            report("headers", 1, 2)
            reported.set()
            if not finish.wait(5):
                raise RuntimeError("Analysis check did not finish")
            return {"groups": [], "page_count": 2}

        with patch("core.voice_split.analyze_pdf_voices", side_effect=pause_analysis):
            with ThreadPoolExecutor(max_workers=1) as executor:
                request = executor.submit(self.client.post, f"{path}/analyze-voices?progress_id={progress_id}")
                try:
                    self.assertTrue(reported.wait(5))
                    status = TestClient(api.app).get(progress_url).json()
                    self.assertEqual(status, {"phase": "headers", "done": 1, "total": 2})
                    self.assertIsNone(self.client.get(f"{path}/voice-analysis-progress/{uuid4()}").json())
                finally:
                    finish.set()
                self.assertEqual(request.result(timeout=5).status_code, 200)
        self.assertIsNone(self.client.get(progress_url).json())

    def test_voice_preview_renders_requested_page_and_header_without_changing_source(self):
        from io import BytesIO
        from PIL import Image

        self.upload("set.pdf", ["Horn 1", "Horn 2"])
        original = self.project / "set.pdf"
        before = original.read_bytes()
        preview = "/projects/Serenade/files/set.pdf/voice-preview/"
        first = self.client.get(preview + "0")
        second = self.client.get(preview + "1")
        full = self.client.get(preview + "1?region=page")

        for response in (first, second, full):
            self.assertEqual(response.status_code, 200, response.text[:100])
            self.assertEqual(response.headers["content-type"], "image/jpeg")
        self.assertNotEqual(first.content, second.content)
        with Image.open(BytesIO(second.content)) as header, Image.open(BytesIO(full.content)) as page:
            self.assertGreater(header.width, 1000)
            self.assertLess(header.height / header.width, page.height / page.width / 3)
        self.assertEqual(self.client.get(preview + "2").status_code, 404)
        self.assertEqual(self.client.get(preview + "-1").status_code, 404)
        self.assertEqual(self.client.get(preview + "0?region=invalid").status_code, 422)
        self.assertEqual(original.read_bytes(), before)

    def test_zip_job_flags_exact_copies_and_keeps_review_on_language_change(self):
        path = self.project.parent / "Serenade.zip"
        source = path.with_suffix(".pdf")
        make_score(source, ["Clarinet 2"])
        with ZipFile(path, "w") as bundle:
            bundle.write(source, "Klarinetten/Part.pdf")
            bundle.write(source, "Klarinetten/Copy.pdf")
        with path.open("rb") as stream:
            response = self.client.post("/projects/Serenade/upload", files={"files": (path.name, stream)})
        self.assertEqual(response.status_code, 200, response.text)
        with patch.object(core.processor, "extract_instrument_name_ocr", side_effect=AssertionError):
            job_id, results = self.run_job()
        part = results["Part.pdf"]
        self.assertEqual(part["duplicate_of"], "Copy.pdf")
        self.assertEqual(part["page_count"], 1)
        self.assertEqual((part["instrument"], part["voice"]), ("Klarinette", "2"))
        part.update(voice="3", reviewed=True)
        self.client.post(f"/jobs/{job_id}/results", json=list(results.values()))
        self.client.post(f"/jobs/{job_id}/language", json={"language": "English"})
        stored = self.client.get(f"/jobs/{job_id}/results").json()
        self.assertTrue(next(r["reviewed"] for r in stored if r["original_filename"] == "Part.pdf"))
        _, names, manifest = self.finalize(job_id, {"Part.pdf": part})
        self.assertEqual([v["voice"] for v in manifest["voices"]], ["3"])
        self.assertTrue(any(name.endswith("Klarinette 3.pdf") for name in names))

    def test_corrected_voice_reaches_job_preview_and_zip(self):
        self.upload("set.pdf", ["Klarinette 1 in B", "Klarinette 1 in B", "Horn in F"])
        # The analysis proposed "Klarinette 1 B" for both pages; the user corrects page 2 to voice 2.
        response = self.client.post("/projects/Serenade/files/set.pdf/split-voices", json={"groups": [
            {"name": "Klarinette 1 B", "pages": [0], "assignment": {"instrument": "Klarinette", "voice": "1", "key": "B", "clef": ""}},
            {"name": "Klarinette 2 B", "pages": [1], "assignment": {"instrument": "Klarinette", "voice": "2", "key": "B", "clef": ""}},
            {"name": "Horn", "pages": [2], "assignment": {"instrument": "Horn", "voice": "", "key": "", "clef": ""}},
        ]})
        self.assertEqual(response.status_code, 200, response.text)

        job_id, results = self.run_job()
        self.assertIsNotNone(datetime.fromisoformat(api.jobs_db[job_id]["created_at"]).tzinfo)
        self.assertEqual(set(results), {"set_Klarinette 1 B.pdf", "set_Klarinette 2 B.pdf", "set_Horn.pdf"})
        second = results["set_Klarinette 2 B.pdf"]
        self.assertEqual((second["instrument"], second["voice"], second["key"], second["assignment_source"]),
                         ("Klarinette", "2", "B", "confirmed"))
        # OCR must not refill the intentionally empty voice and key.
        self.assertEqual((results["set_Horn.pdf"]["voice"], results["set_Horn.pdf"]["key"]), ("", ""))

        paths, names, manifest = self.finalize(job_id, results)
        expected = {"Unassigned/Synthetische Serenade - Klarinette 1.pdf",
                    "Unassigned/Synthetische Serenade - Klarinette 2.pdf",
                    "Unassigned/Synthetische Serenade - Horn.pdf"}
        self.assertEqual(set(paths), expected)
        self.assertTrue(expected <= set(names))
        self.assertEqual({v["voice"] for v in manifest["voices"] if v["instrument"] == "Klarinette"}, {"1", "2"})
        self.assertEqual({v["project_file"] for v in manifest["voices"]}, set(results))

    def test_resplit_exports_only_current_voices_and_archives_previous_versions(self):
        self.upload("set.pdf", ["Klarinette 1 in B", "Klarinette 1 in B"])
        self.upload("other.pdf", ["Horn"])
        split = "/projects/Serenade/files/set.pdf/split-voices"
        first = {"groups": [
            {"name": "Klarinette 1", "pages": [0], "assignment": {"instrument": "Klarinette", "voice": "1"}},
            {"name": "Unbekannt", "pages": [1]},
        ]}
        response = self.client.post(split, json=first)
        self.assertEqual(response.status_code, 200, response.text)
        initial = {name: (self.project / name).read_bytes() for name in response.json()["created_files"]}
        original = (self.project / "set.pdf").read_bytes()
        self.client.post("/projects/Serenade/files/other.pdf/split-voices", json={"groups": [
            {"name": "Horn", "pages": [0], "assignment": {"instrument": "Horn"}},
        ]})
        self.upload("set_Manuell.pdf", ["Tuba"])
        # Hold the export's shared lock and verify a concurrent split cannot change the inputs.
        second = {"groups": [{
            "name": "Klarinette 2", "pages": [0, 1],
            "assignment": {"instrument": "Klarinette", "voice": "2"},
        }]}
        with project_voice_lock(self.project):
            self.assertEqual(self.client.post(split, json=second).status_code, 409)

        # An invalid or empty replacement leaves the active set intact.
        self.assertEqual(self.client.post(split, json={"groups": [{"name": "Bad", "pages": [0, 99]}]}).status_code, 400)
        self.assertEqual(self.client.post(split, json={"groups": []}).json()["created_files"], [])
        for filename, contents in initial.items():
            self.assertEqual((self.project / filename).read_bytes(), contents)

        response = self.client.post(split, json=second)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["created_files"], ["set_Klarinette 2.pdf"])
        [archive] = (self.project / ".previous-voice-splits" / "set.pdf").iterdir()
        for filename, contents in initial.items():
            self.assertFalse((self.project / filename).exists())
            self.assertEqual((archive / filename).read_bytes(), contents)
            self.assertIsNotNone(load_voice_record(archive, filename))
        self.assertEqual(load_confirmed_assignment(archive, "set_Klarinette 1.pdf")["voice"], "1")
        self.assertEqual((self.project / "set.pdf").read_bytes(), original)

        job_id, results = self.run_job()
        self.assertEqual(set(results), {"set_Klarinette 2.pdf", "other_Horn.pdf", "set_Manuell.pdf"})
        _, names, manifest = self.finalize(job_id, results)
        self.assertEqual([v["voice"] for v in manifest["voices"] if v["instrument"] == "Klarinette"], ["2"])
        self.assertTrue(any(name.endswith("Klarinette 2.pdf") for name in names))
        self.assertFalse(any(name.endswith("Klarinette 1.pdf") for name in names))

    def test_different_source_with_same_name_preserves_previous_parts(self):
        self.upload("set.pdf", ["Horn"])
        split = "/projects/Serenade/files/set.pdf/split-voices"
        payload = {"groups": [{"name": "Part", "pages": [0]}]}
        self.assertEqual(self.client.post(split, json=payload).status_code, 200)
        previous = self.project / "set_Part.pdf"
        contents = previous.read_bytes()
        make_score(self.project / "set.pdf", ["Tuba"])
        self.assertEqual(self.client.post(split, json=payload).json()["created_files"], ["set_Part (2).pdf"])
        self.assertEqual(previous.read_bytes(), contents)

    def test_reuploaded_identical_source_replaces_its_previous_parts(self):
        self.upload("set.pdf", ["Klarinette 1 in B", "Horn"])
        split = "/projects/Serenade/files/set.pdf/split-voices"
        groups = [{"name": "Klarinette 1", "pages": [0], "assignment": {"instrument": "Klarinette", "voice": "1"}},
                  {"name": "Horn", "pages": [1], "assignment": {"instrument": "Horn"}}]
        self.assertEqual(self.client.post(split, json={"groups": groups}).status_code, 200)
        # Deleting the original clears its split marker; the same file comes back.
        original = (self.project / "set.pdf").read_bytes()
        self.client.request("DELETE", "/projects/Serenade/files", json=["set.pdf"])
        response = self.client.post("/projects/Serenade/upload", files={"files": ("set.pdf", original)})
        self.assertEqual(response.status_code, 200, response.text)
        groups[0] = {"name": "Klarinette 2", "pages": [0], "assignment": {"instrument": "Klarinette", "voice": "2"}}
        response = self.client.post(split, json={"groups": groups})
        self.assertEqual(response.json()["created_files"], ["set_Klarinette 2.pdf", "set_Horn.pdf"])
        _, results = self.run_job()
        self.assertEqual(set(results), {"set_Klarinette 2.pdf", "set_Horn.pdf"})

    def test_job_reports_parts_changed_after_it_read_them(self):
        self.upload("set.pdf", ["Klarinette 1 in B", "Horn"])
        split = "/projects/Serenade/files/set.pdf/split-voices"
        horn = {"name": "Horn", "pages": [1], "assignment": {"instrument": "Horn"}}
        self.client.post(split, json={"groups": [
            {"name": "Klarinette 1", "pages": [0], "assignment": {"instrument": "Klarinette", "voice": "1"}}, horn]})
        job_id, _ = self.run_job()
        defaults = f"/jobs/{job_id}/export-defaults"
        self.assertEqual(self.client.get(defaults).json()["outdated_files"], [])
        self.client.post(split, json={"groups": [
            {"name": "Klarinette 2", "pages": [0], "assignment": {"instrument": "Klarinette", "voice": "2"}}, horn]})
        # The Horn part was written again, so its content changed as well.
        self.assertEqual(self.client.get(defaults).json()["outdated_files"],
                         ["set_Horn.pdf", "set_Klarinette 1.pdf", "set_Klarinette 2.pdf"])

    def test_file_list_shows_the_confirmed_part_of_each_pdf(self):
        self.upload("set.pdf", ["Posaune 1", "Horn"])
        confirmed = {"instrument": "Posaune", "voice": "1", "key": "", "clef": "Bassschlüssel"}
        self.client.post("/projects/Serenade/files/set.pdf/split-voices", json={"groups": [
            {"name": "Posaune 1", "pages": [0], "assignment": confirmed}, {"name": "Rest", "pages": [1]}]})
        files = {f["filename"]: f for f in self.client.get("/projects/Serenade/files").json()}
        self.assertEqual({name: (f["assignment"], f["source"], f["split_source"]) for name, f in files.items()}, {
            "set.pdf": (None, None, True),
            "set_Posaune 1.pdf": (confirmed, "set.pdf", False),
            "set_Rest.pdf": (None, "set.pdf", False),
        })

    def test_nested_split_cannot_silently_orphan_parts(self):
        self.upload("set.pdf", ["Horn"])
        payload = {"groups": [{"name": "Part", "pages": [0]}]}
        path = "/projects/Serenade/files/{}/split-voices"
        for filename in ("set.pdf", "set_Part.pdf"):
            self.assertEqual(self.client.post(path.format(filename), json=payload).status_code, 200)
        self.assertEqual(self.client.post(path.format("set.pdf"), json=payload).status_code, 400)
        self.assertTrue((self.project / "set_Part_Part.pdf").exists())

    def test_file_deletion_validates_entire_selection_before_removing_any_pdf(self):
        self.upload("set.pdf", ["Horn"])
        response = self.client.request("DELETE", "/projects/Serenade/files", json=["set.pdf", ".voice-split.lock"])
        self.assertEqual(response.status_code, 400)
        self.assertTrue((self.project / "set.pdf").exists())
        self.assertEqual(self.client.post("/projects/", json={"name": "one/two"}).status_code, 422)

    def test_files_stay_while_an_export_reads_them(self):
        self.upload("set.pdf", ["Horn"])
        with project_voice_lock(self.project):
            response = self.client.request("DELETE", "/projects/Serenade/files", json=["set.pdf"])
        self.assertEqual(response.status_code, 409)
        self.assertTrue((self.project / "set.pdf").exists())
        response = self.client.request("DELETE", "/projects/Serenade/files", json=["set.pdf"])
        self.assertEqual(response.json()["deleted_files"], ["set.pdf"])

    def test_job_deletion_only_removes_its_own_zip(self):
        self.upload("set.pdf", ["Horn"])
        job_id, results = self.run_job()
        self.finalize(job_id, results)
        unrelated = self.exports / f"other-{job_id[:8]}.zip"
        unrelated.touch()
        self.assertEqual(self.client.delete(f"/jobs/{job_id}").status_code, 200)
        self.assertTrue(unrelated.exists())
        self.assertFalse((self.exports / f"export-{job_id}.zip").exists())
        self.assertFalse((self.exports / job_id).exists())
        self.assertEqual(self.client.delete(f"/jobs/{job_id}").status_code, 404)

    def test_invalid_draft_cannot_break_review(self):
        self.upload("set.pdf", ["Horn"])
        path = "/projects/Serenade/files/set.pdf"
        with patch("core.voice_split.analyze_pdf_voices", return_value={"groups": [], "page_count": 1}):
            fresh = self.client.post(path + "/analyze-voices").json()
            draft = {**fresh, "groups": [{"name": "Incomplete"}], "separate_sets": []}
            self.assertEqual(self.client.put(path + "/voice-draft", json=draft).status_code, 422)
            target = self.project / ".voice-drafts" / "set.pdf.json"
            target.parent.mkdir()
            target.write_text(json.dumps(draft))
            self.assertEqual(self.client.post(path + "/analyze-voices?resume_draft=true").json(), fresh)

    def test_failed_publish_restores_previous_pdf_and_sidecar(self):
        self.upload("set.pdf", ["Horn"])
        split = "/projects/Serenade/files/set.pdf/split-voices"
        response = self.client.post(split, json={"groups": [
            {"name": "Horn", "pages": [0], "assignment": {"instrument": "Horn", "voice": "1"}},
        ]})
        self.assertEqual(response.status_code, 200, response.text)
        pdf = self.project / "set_Horn.pdf"
        original = pdf.read_bytes()
        link = os.link

        def fail_sidecar(source, target):
            if target.suffix == ".json":
                raise OSError("simulated publish failure")
            return link(source, target)

        with patch("core.voice_split_revisions.os.link", side_effect=fail_sidecar):
            response = self.client.post(split, json={"groups": [
                {"name": "Horn", "pages": [0], "assignment": {"instrument": "Horn", "voice": "2"}},
            ]})
        self.assertEqual(response.status_code, 500, response.text)
        self.assertEqual(pdf.read_bytes(), original)
        self.assertEqual(load_confirmed_assignment(self.project, pdf.name)["voice"], "1")

    def test_project_list_counts_included_draft_parts_and_ignores_stale_sources(self):
        self.upload("set.pdf", ["Horn", "Oboe", "Cover", "Unknown", "Tuba"])
        path = "/projects/Serenade/files/set.pdf"
        draft = {
            "source_revision": api.ReviewSource.load(self.project / "set.pdf").revision,
            "page_count": 5, "separate_sets": [],
            "groups": [{"name": "Part", "assignment": {"instrument": name}, "review": True,
                        "reviewed": i in (0, 3), "excluded": i == 2, "pages": [{"page": i, "skipped": i == 4}]}
                       for i, name in enumerate(["Horn", "Oboe", "Cover", "Unknown", "Tuba"])],
        }
        def summary():
            return next(p for p in self.client.get("/projects").json() if p["name"] == "Serenade")["review"]

        self.assertEqual(self.client.put(path + "/voice-draft", json=draft).status_code, 200)
        self.assertEqual(summary(), {"filename": "set.pdf", "parts": 3, "open": 2})
        draft["groups"][1]["reviewed"] = True
        self.assertEqual(self.client.put(path + "/voice-draft", json=draft).status_code, 200)
        self.assertEqual(summary()["open"], 1)
        make_score(self.project / "set.pdf", ["Other"])
        self.assertIsNone(summary())

    def test_review_draft_resumes_without_analysis_and_is_bound_to_source(self):
        self.upload("set.pdf", ["Horn"])
        path = "/projects/Serenade/files/set.pdf"
        analyzed = {"groups": [], "page_count": 1}
        with patch("core.voice_split.analyze_pdf_voices", return_value=analyzed) as analyze:
            fresh = self.client.post(path + "/analyze-voices?resume_draft=true").json()
            draft = {"source_revision": fresh["source_revision"], "page_count": 1,
                     "groups": [{"name": "Horn 2", "pages": [{"page": 0}], "reviewed": True,
                                 "assignment": {"instrument": "Horn", "voice": "2", "key": "", "clef": ""}}],
                     "separate_sets": []}
            duplicate = {**draft, "page_count": 2, "groups": draft["groups"] * 2}
            self.assertEqual(self.client.put(path + "/voice-draft", json=duplicate).status_code, 422)
            saved = self.client.put(path + "/voice-draft", json=draft)
            self.assertEqual(saved.status_code, 200, saved.text)
            self.assertEqual(self.client.post(path + "/analyze-voices?resume_draft=true").json(), {"draft": draft})
            analyze.assert_called_once()
            make_score(self.project / "set.pdf", ["Changed Horn"])
            changed = self.client.post(path + "/analyze-voices?resume_draft=true").json()
            self.assertNotIn("draft", changed)
            self.assertNotEqual(changed["source_revision"], draft["source_revision"])
            self.assertEqual(self.client.put(path + "/voice-draft", json=draft).status_code, 409)
            self.assertEqual(self.client.post(path + "/split-voices", json={
                "source_revision": draft["source_revision"], "groups": [{"name": "Stale", "pages": [0]}],
            }).status_code, 409)
            updated = {**draft, "source_revision": changed["source_revision"]}
            self.assertEqual(self.client.put(path + "/voice-draft", json=updated).status_code, 200)
            self.assertEqual(self.client.post(path + "/split-voices", json={
                "source_revision": updated["source_revision"], "groups": [{"name": "Horn", "pages": [0]}],
            }).status_code, 200)
            self.assertNotIn("draft", self.client.post(path + "/analyze-voices?resume_draft=true").json())

    def test_language_change_keeps_confirmed_assignment(self):
        self.upload("set.pdf", ["Horn in F"])
        self.client.post("/projects/Serenade/files/set.pdf/split-voices", json={"groups": [
            {"name": "Horn", "pages": [0], "assignment": {"instrument": "Horn", "voice": "2", "key": "F", "clef": ""}},
        ]})
        job_id, _ = self.run_job()
        self.client.post(f"/jobs/{job_id}/language", json={"language": "English"})
        [result] = self.client.get(f"/jobs/{job_id}/results").json()
        self.assertEqual((result["instrument"], result["voice"], result["key"]), ("Horn", "2", "F"))

    def test_older_import_without_confirmation_uses_ocr_suggestion(self):
        # An older split client sent only names; a plain upload was never split.
        self.upload("set.pdf", ["Flöte", "Oboe"])
        self.client.post("/projects/Serenade/files/set.pdf/split-voices",
                         json={"groups": [{"name": "Flöte", "pages": [0]}, {"name": "Oboe", "pages": [1]}]})
        self.upload("single.pdf", ["Tuba"])

        job_id, results = self.run_job()
        for result in results.values():
            self.assertEqual(result["assignment_source"], "ocr")
            self.assertEqual(result["instrument"], "Trompete")
        # Manual correction in the job review remains possible.
        edited = [{**r, "instrument": "Tuba", "voice": ""} if name == "single.pdf" else r for name, r in results.items()]
        self.client.post(f"/jobs/{job_id}/results", json=edited)
        stored = {r["original_filename"]: r for r in self.client.get(f"/jobs/{job_id}/results").json()}
        self.assertEqual(stored["single.pdf"]["instrument"], "Tuba")

    def test_confirmation_survives_restart_and_deleting_file_removes_it(self):
        self.upload("set.pdf", ["Posaune 1", "Posaune 1"])
        self.client.post("/projects/Serenade/files/set.pdf/split-voices", json={"groups": [
            {"name": "Posaune 1", "pages": [0], "assignment": {"instrument": "Posaune", "voice": "1", "key": "", "clef": "Bass"}},
            {"name": "Posaune 1", "pages": [1], "assignment": {"instrument": "Posaune", "voice": "2", "key": "", "clef": "Tenor"}},
        ]})
        # Simulate a restart: in-memory job state is gone, only disk state remains.
        api_jobs.jobs_db.clear()
        api_jobs.load_jobs()
        _, results = self.run_job()
        self.assertEqual(results["set_Posaune 1.pdf"]["voice"], "1")
        self.assertEqual(results["set_Posaune 1.pdf"]["clef"], "Bass")
        self.assertEqual(results["set_Posaune 1 (2).pdf"]["voice"], "2")
        self.assertEqual(results["set_Posaune 1 (2).pdf"]["clef"], "Tenor")

        self.client.request("DELETE", "/projects/Serenade/files", json=["set_Posaune 1.pdf"])
        self.assertFalse((self.project / ".voice-assignments" / "set_Posaune 1.pdf.json").exists())


if __name__ == "__main__":
    unittest.main()
