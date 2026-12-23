"""Only synthetic PDFs: exercise the layout used by previews, OCR, review and export."""
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from PIL import Image
import pymupdf as fitz

import api
import api_jobs
from core.pdf_preparation import PageRule, Preparation, ReviewSource, preparation_path
from core.project_files import project_voice_lock
from core.voice_assignments import load_voice_record


class PageLayoutTests(unittest.TestCase):
    def test_two_up_set_with_one_final_half(self):
        plan = Preparation(standard=PageRule(direction="horizontal"),
                           exceptions={32: PageRule(direction="horizontal", keep="first")})
        with fitz.open() as doc:
            for i in range(33):
                page = doc.new_page(width=300, height=400)
                page.insert_text((30, 40), str(2 * i + 1))
                page.insert_text((30, 240), str(2 * i + 2))
            plan.apply(doc)
            self.assertEqual([p.get_text().strip() for p in doc], [str(n) for n in range(1, 66)])

    def test_cut_uses_displayed_rotation_and_existing_crop_origin(self):
        for angle in (0, 90, 180, 270):
            with self.subTest(angle=angle), fitz.open() as doc:
                page = doc.new_page(width=440, height=660)
                page.draw_rect((0, 0, 220, 330), fill=(1, 0, 0))
                page.draw_rect((220, 330, 440, 660), fill=(0, 0, 1))
                page.set_cropbox((20, 30, 420, 630))
                page.set_rotation(angle)
                before = page.get_pixmap()
                rule = PageRule(direction="vertical", keep="second", position=25, margins={"top": 10})
                Preparation(standard=rule).apply(doc)
                after = doc[0].get_pixmap()
                self.assertEqual((after.width, after.height), (before.width * .75, before.height * .9))
                for x in (5, after.width - 5):
                    for y in (5, after.height - 5):
                        self.assertEqual(after.pixel(x, y), before.pixel(x + before.width // 4, y + before.height // 10))


    def test_turn_applies_before_cut_and_upright_sheets_can_stay_whole(self):
        with fitz.open() as doc:
            doc.new_page(width=400, height=300)
            doc.new_page(width=300, height=400)
            rule = PageRule(direction="vertical", landscape_only=True)
            plan = Preparation(standard=rule, exceptions={1: rule.model_copy(update={"rotation": 90})})
            plan.apply(doc)
            self.assertEqual([(p.rect.width, p.rect.height) for p in doc], [(200, 300)] * 2 + [(200, 300)] * 2)
        with fitz.open() as doc:
            doc.new_page(width=300, height=400)
            Preparation(standard=rule).apply(doc)
            self.assertEqual([tuple(p.rect) for p in doc], [(0, 0, 300, 400)])

    def test_revision_of_plans_saved_by_older_versions_is_unchanged(self):
        margins = {"top": 5.0, "bottom": 0.0, "left": 0.0, "right": 0.0}
        rule = {"direction": "horizontal", "position": 50.0, "keep": "both", "margins": margins}
        old = {"standard": rule, "exceptions": {"1": rule}}
        expected = sha256(("digest" + json.dumps(old, sort_keys=True)).encode()).hexdigest()
        self.assertEqual(ReviewSource("digest", Preparation.model_validate(old)).revision, expected)


class PreparationFlowTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.project = Path(temp.name) / "Test"
        self.project.mkdir()
        uploads = patch.object(api, "UPLOAD_DIR", temp.name)
        uploads.start()
        self.addCleanup(uploads.stop)
        self.source = self.project / "set.pdf"
        with fitz.open() as doc:
            page = doc.new_page(width=400, height=600)
            page.insert_text((30, 30), "Horn 1 in F")
            page.insert_text((30, 330), "Trompete 2")
            page = doc.new_page(width=400, height=600)
            page.insert_text((30, 30), "Oboe")
            doc.set_metadata({"title": "Serenade", "author": "Tester"})
            doc.save(self.source)
        self.original = self.source.read_bytes()
        self.client = TestClient(api.app)
        self.base = "/projects/Test/files/set.pdf"
        self.url = self.base + "/preparation"
        self.initial = self.client.get(self.url).json()
        self.plan = {"standard": {"direction": "horizontal"},
                     "exceptions": {"1": {"direction": "horizontal", "keep": "first"}}}

    def prepare(self):
        response = self.client.put(self.url, json={"revision": self.initial["revision"], "plan": self.plan})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["page_count"], 3)
        return response.json()["revision"]

    def test_same_pages_in_analysis_preview_split_and_export(self):
        revision = self.prepare()
        self.assertEqual(self.client.get(self.url).json()["revision"], revision)
        self.assertEqual(len(self.client.get("/projects/Test/files").json()), 1)
        analysis = self.client.post(self.base + "/analyze-voices").json()
        self.assertEqual(analysis["source_revision"], revision)
        self.assertEqual([g["instrument"] for g in analysis["groups"]], ["Horn", "Trompete", "Oboe"])
        for region, n, height in (("original", 1, 1800), ("page", 2, 1350), ("header", 1, 297)):
            result = self.client.get(f"{self.base}/voice-preview/{n}?region={region}&revision={revision}")
            with Image.open(BytesIO(result.content)) as image:
                self.assertAlmostEqual(image.height, height, delta=1)
        self.assertEqual(self.client.get(self.base + "/voice-preview/3").status_code, 404)
        self.assertEqual(self.client.get(self.base + "/voice-preview/2?region=original").status_code, 404)

        groups = [{"name": "Part", "pages": [1, 2], "assignment": {"instrument": "Trompete"}}]
        response = self.client.post(self.base + "/split-voices", json={"groups": groups, "source_revision": revision})
        self.assertEqual(response.status_code, 200, response.text)
        [name] = response.json()["created_files"]
        self.assertEqual(list(api_jobs.active_pdfs(self.project)), [name])
        record = load_voice_record(self.project, name)
        self.assertEqual(record["source_regions"], [[0, [0, .5, 1, 1]], [1, [0, 0, 1, .5]]])
        with fitz.open(self.project / name) as voice:
            self.assertEqual([p.get_text().strip() for p in voice], ["Trompete 2", "Oboe"])
            self.assertEqual(voice.metadata["title"], "Serenade")
            self.assertEqual(voice.metadata["author"], "Tester")
        job = self.project / "job"
        job.mkdir()
        request = api_jobs.ExportJobRequest(do_split=True, auto_deskew=False, auto_enhance=False,
                                            crop={"x": 0, "y": 0, "width": 100, "height": 100})
        result = api_jobs._process_single_file(name, self.project, job, request)
        self.assertEqual(result["page_count"], 2)
        self.assertEqual(result["assignment_source"], "confirmed")
        self.assertEqual(self.source.read_bytes(), self.original)

    def test_processing_uses_the_preparation_of_an_unsplit_pdf(self):
        self.assertEqual(self.initial["sizes"], [[400, 600]] * 2)
        inputs = api_jobs.active_pdfs(self.project)
        self.plan["standard"]["rotation"] = 180
        self.prepare()
        self.assertEqual(api_jobs.outdated_inputs({"inputs": inputs}, self.project), ["set.pdf"])
        job = self.project / "job"
        job.mkdir()
        request = api_jobs.ExportJobRequest(do_split=True, auto_deskew=False, auto_enhance=False, output_format="",
                                            crop={"x": 0, "y": 0, "width": 100, "height": 100})
        result = api_jobs._process_single_file("set.pdf", self.project, job, request)
        self.assertEqual(result["page_count"], 3)
        self.assertEqual(self.source.read_bytes(), self.original)
        turned = self.client.get(f"{self.base}/voice-preview/0?region=original&rotation=90").content
        with Image.open(BytesIO(turned)) as image:
            self.assertGreater(image.width, image.height)

    def test_overlay_shows_the_ink_of_all_sheets_without_exceptions(self):
        def dark(query, x, y):
            response = self.client.get(self.base + "/sheet-overlay" + query)
            self.assertEqual(response.status_code, 200, response.text)
            with Image.open(BytesIO(response.content)) as image:
                scale = image.height / 600
                return image.crop([round(v * scale) for v in (x, y, x + 60, y + 15)]).getextrema()[0] < 150

        with fitz.open() as doc:
            doc.new_page(width=400, height=600).insert_text((30, 30), "Horn")
            # Larger sheets are stretched, because margins are fractions of each sheet.
            doc.new_page(width=800, height=1200).insert_text((60, 1160), "Oboe", fontsize=22)
            doc.save(self.source)
        self.assertEqual([dark("", 30, 18), dark("", 30, 568), dark("", 200, 300)], [True, True, False])
        self.assertEqual([dark("?without=1", 30, 18), dark("?without=1", 30, 568)], [True, False])
        self.assertEqual(self.client.get(self.base + "/sheet-overlay?without=0&without=1").status_code, 404)

    def test_a_small_format_may_lie_at_the_edge_of_the_sheet(self):
        self.plan = {"standard": {"margins": {"bottom": 65, "right": 29.5}}}
        self.assertEqual(self.client.put(self.url, json={"revision": self.initial["revision"], "plan": self.plan}).status_code, 200)
        plan = {"standard": {"margins": {"bottom": 65, "top": 30}}}
        self.assertEqual(self.client.put(self.url, json={"revision": self.initial["revision"], "plan": plan}).status_code, 422)

    def test_assign_a_single_pdf_and_keep_the_origin_of_a_part(self):
        horn = {"instrument": "Horn", "voice": "1", "key": "F", "clef": ""}
        url = self.base + "/assignment"
        before = {"inputs": api_jobs.active_pdfs(self.project), "assignments": {}}
        self.assertEqual(self.client.put(url, json=horn).json()["assignment"], horn)
        self.assertEqual(self.client.get("/projects/Test/files").json()[0]["assignment"], horn)
        self.assertEqual(api_jobs.outdated_inputs(before, self.project), ["set.pdf"])
        self.assertIsNone(self.client.put(url, json={"voice": "2"}).json()["assignment"])
        self.assertEqual(api_jobs.outdated_inputs(before, self.project), [])
        self.assertEqual(self.source.read_bytes(), self.original)

        revision = self.prepare()
        [name] = self.client.post(self.base + "/split-voices", json={
            "groups": [{"name": "Part", "pages": [1]}], "source_revision": revision}).json()["created_files"]
        old = load_voice_record(self.project, name)
        part = f"/projects/Test/files/{name}/assignment"
        with project_voice_lock(self.project):
            self.assertEqual(self.client.put(part, json=horn).status_code, 409)
        self.assertEqual(self.client.put(part, json=horn).status_code, 200)
        self.assertEqual(load_voice_record(self.project, name), {**old, "assignment": horn})
        self.assertEqual(self.client.put(url, json=horn).status_code, 409)  # Now a split source.

    def test_draft_requires_explicit_discard_and_stale_reviews_cannot_write(self):
        revision = self.prepare()
        draft = {"source_revision": revision, "page_count": 3, "separate_sets": [],
                 "groups": [{"name": "Draft", "assignment": {}, "pages": [{"page": i} for i in range(2)] + [{"page": 2, "skipped": True}]}]}
        with project_voice_lock(self.project):
            self.assertEqual(self.client.put(self.base + "/voice-draft", json=draft).status_code, 200)
            blocked = self.client.put(self.url, json={"revision": revision, "plan": {}, "discard_draft": True})
            self.assertEqual(blocked.status_code, 409)
        self.assertTrue(self.client.get(self.url).json()["has_draft"])
        same = self.client.put(self.url, json={"plan": self.plan, "revision": revision})
        self.assertEqual(same.json()["revision"], revision)
        reset = {"revision": revision, "plan": {}}
        self.assertEqual(self.client.put(self.url, json=reset).status_code, 409)
        self.assertEqual(self.client.post(self.base + "/analyze-voices?resume_draft=true").json()["draft"], draft)
        self.assertEqual(self.client.put(self.url, json={**reset, "discard_draft": True}).status_code, 200)
        self.assertEqual(self.client.get(self.url).json(), self.initial)
        self.assertFalse(preparation_path(self.source).exists())
        self.assertEqual(self.client.put(self.url, json=reset).status_code, 409)
        self.assertEqual(self.client.get(self.base + "/voice-preview/0?revision=" + revision).status_code, 409)
        self.assertEqual(self.client.post(self.base + "/analyze-voices?revision=" + revision).status_code, 409)
        self.assertEqual(self.client.put(self.base + "/voice-draft", json=draft).status_code, 409)
        self.assertEqual(self.client.post(self.base + "/split-voices",
                                         json={"source_revision": revision, "groups": []}).status_code, 409)

    def test_new_layout_replaces_previous_parts_of_same_original_and_delete_cleans_up(self):
        split = self.base + "/split-voices"
        groups = [{"name": "Old", "pages": [0]}]
        self.assertEqual(self.client.post(split, json={"groups": groups}).status_code, 200)
        revision = self.prepare()
        self.assertEqual(self.client.post(split, json={"groups": groups}).status_code, 409)
        self.assertEqual(list(api_jobs.active_pdfs(self.project)), ["set_Old.pdf"])
        response = self.client.post(split, json={"groups": [{"name": "New", "pages": [2]}],
                                               "source_revision": revision})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(list(api_jobs.active_pdfs(self.project)), ["set_New.pdf"])
        self.assertEqual(len(list(self.project.glob(".previous-voice-splits/**/set_Old.pdf"))), 1)
        self.client.request("DELETE", "/projects/Test/files", json=["set.pdf"])
        self.assertFalse(preparation_path(self.source).exists())

    def test_invalid_or_stale_plan_never_changes_the_source(self):
        for invalid in ({"position": 0}, {"position": 101}, {"keep": "second"},
                        {"direction": "diagonal"}, {"margins": {"top": -2}}):
            result = self.client.put(self.url, json={"revision": self.initial["revision"], "plan": {"standard": invalid}})
            self.assertEqual(result.status_code, 422)
        for index in (-1, 2):
            result = self.client.put(self.url, json={"revision": self.initial["revision"],
                                                     "plan": {"exceptions": {str(index): {}}}})
            self.assertEqual(result.status_code, 400)
        self.assertEqual(self.source.read_bytes(), self.original)
        self.assertEqual(self.client.get(self.url).json(), self.initial)
