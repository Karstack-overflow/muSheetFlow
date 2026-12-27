"""Projects where every PDF is a piece of its own: choice, recognition, review and ZIP."""
from hashlib import sha256
from datetime import datetime, timezone
import io
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile

from fastapi.testclient import TestClient
import pymupdf as fitz

import api
import api_jobs
from core.mapping import DEFAULT_MAPPING
from core.piece_export import plan_pieces
from core.score_metadata import read_score_metadata
from core.title_recognition import PieceSuggestion, Suggestion
from synthetic_pieces import PART, piece, right, title

CROP = {"x": 0, "y": 0, "width": 100, "height": 100}


def _part(source, title="", instrument="", voice=""):
    return {"source": source, "revision": "1", "title": title, "composer": "", "arranger": "",
            "instrument": instrument, "voice": voice}


class PieceNameTests(unittest.TestCase):
    def names(self, *pieces):
        return [entry["path"] for entry in plan_pieces(pieces)]

    def test_equal_titles_get_the_part_and_then_a_number(self):
        self.assertEqual(self.names(_part("a.pdf", "Abendlied"), _part("b.pdf", "Morgenlied")),
                         ["Abendlied.pdf", "Morgenlied.pdf"])
        self.assertEqual(self.names(_part("a.pdf", "Abendlied", "Trompete", "1"), _part("b.pdf", "abendlied", "Horn", "2")),
                         ["Abendlied Trompete 1.pdf", "abendlied Horn 2.pdf"])
        self.assertEqual(self.names(*[_part(f"{n}.pdf", "Abendlied", "Trompete", "1") for n in range(3)]),
                         ["Abendlied.pdf", "Abendlied (2).pdf", "Abendlied (3).pdf"])
        self.assertEqual(self.names(_part("a.pdf", "Lied"), _part("b.pdf", "Lied"), _part("c.pdf", "Lied (2)")),
                         ["Lied.pdf", "Lied (3).pdf", "Lied (2).pdf"])

    def test_names_are_safe_and_a_missing_title_keeps_the_file_name(self):
        self.assertEqual(self.names(_part("a.pdf", "../Kult/Tour: 2?"), _part("Scan 7.pdf"), _part("c.pdf", "CON")),
                         ["Kult_Tour_ 2.pdf", "Scan 7.pdf", "_CON.pdf"])


class PieceProjectTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        self.uploads, self.exports = root / "uploads", root / "exports"
        self.uploads.mkdir()
        self.exports.mkdir()
        for patcher in (patch.object(api, "UPLOAD_DIR", str(self.uploads)), patch.object(api, "OUTPUT_DIR", str(self.exports)),
                        patch.object(api_jobs, "OUTPUT_DIR", str(self.exports)), patch.dict(api.jobs_db, clear=True),
                        patch("core.title_recognition.load_mapping", return_value=DEFAULT_MAPPING)):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.client = TestClient(api.app)
        self.project = self.uploads / "Trompete"

    def create(self, **details):
        return self.client.post("/projects/", json={"name": "Trompete", "workflow": "pieces", **details})

    def upload(self, **pieces):
        files = [("files", (f"{name}.pdf", document.tobytes(), "application/pdf")) for name, document in pieces.items()]
        response = self.client.post("/projects/Trompete/upload", files=files)
        self.assertEqual(response.status_code, 200, response.text)

    def pieces(self):
        return {item["filename"]: item for item in self.client.get("/projects/Trompete/pieces").json()["pieces"]}

    def recognize(self):
        self.assertEqual(self.client.post("/projects/Trompete/pieces/recognition").status_code, 200)
        return self.pieces()

    def enter(self, filename, **fields):
        return self.client.put(f"/projects/Trompete/files/{filename}/piece", json=fields)

    def export(self, **options):
        response = self.client.post("/projects/Trompete/pieces/export", json={"crop": CROP, **options})
        self.assertEqual(response.status_code, 200, response.text)
        return self.client.get(f"/jobs/{response.json()['job_id']}").json()

    def unzip(self, job):
        archive = ZipFile(io.BytesIO(self.client.get(f"/jobs/{job['id']}/download").content))
        return {name: fitz.open(stream=archive.read(name), filetype="pdf") for name in archive.namelist()}

    def test_projects_without_a_choice_split_a_piece_into_parts(self):
        self.client.post("/projects/", json={"name": "Neu"})
        self.assertFalse((self.uploads / "Neu" / "settings.json").exists())
        old = self.uploads / "Alt"
        old.mkdir()
        (old / "settings.json").write_text(json.dumps({"title": "Suite", "tab": "parts"}))
        self.create()
        self.assertEqual({p["name"]: p["workflow"] for p in self.client.get("/projects").json()},
                         {"Alt": "parts", "Neu": "parts", "Trompete": "pieces"})
        self.assertEqual(self.client.get("/projects/Alt/pieces").status_code, 409)
        self.assertEqual(self.client.get("/projects/Alt/settings").json(), {"title": "Suite", "tab": "parts"})

    def test_the_choice_stays_with_the_project(self):
        self.create()
        self.assertEqual(self.create(workflow="parts").status_code, 409)
        # An older client does not know the field and sends the settings without it.
        self.client.put("/projects/Trompete/settings", json={"tab": "upload"})
        self.assertEqual(self.client.get("/projects/Trompete/settings").json()["workflow"], "pieces")

    def test_recognizes_every_pdf_and_keeps_entries(self):
        self.create()
        self.upload(a=piece(PART, title("Winterabend"), right("Komp.: Otto Schnee")), b=piece(PART))
        self.assertFalse(self.pieces()["a.pdf"]["recognized"])
        found = self.recognize()
        self.assertTrue(all(item["recognized"] for item in found.values()))
        self.assertEqual((found["a.pdf"]["title"]["value"], found["a.pdf"]["composer"]["status"]), ("Winterabend", "sure"))
        self.assertEqual(found["b.pdf"]["title"]["status"], "empty")

        self.enter("b.pdf", title="  Herbstlied ", composer="")
        self.assertEqual((self.pieces()["b.pdf"]["title"]["value"], self.pieces()["b.pdf"]["composer"]["status"]),
                         ("Herbstlied", "confirmed"))
        # A new preparation is read again without touching the entry.
        preparation = self.client.get("/projects/Trompete/files/b.pdf/preparation").json()
        self.client.put("/projects/Trompete/files/b.pdf/preparation",
                        json={"revision": preparation["revision"], "plan": {"standard": {"margins": {"top": 5}}}})
        self.assertFalse(self.pieces()["b.pdf"]["recognized"])
        self.assertEqual(self.recognize()["b.pdf"]["title"]["value"], "Herbstlied")
        self.enter("b.pdf", title=None)
        self.assertEqual(self.pieces()["b.pdf"]["title"]["status"], "empty")
        self.assertEqual(self.pieces()["b.pdf"]["composer"]["status"], "confirmed")

    def test_confirming_accepts_all_fields_as_they_are(self):
        self.create()
        self.upload(a=piece(PART, title("Winterabend"), right("Otto Schnee")))
        self.recognize()
        self.enter("a.pdf", title="Winternacht")
        self.client.post("/projects/Trompete/files/a.pdf/piece/confirmation")
        found = self.pieces()["a.pdf"]
        self.assertEqual([(found[name]["value"], found[name]["status"]) for name in ("title", "composer", "arranger")],
                         [("Winternacht", "confirmed"), ("Otto Schnee", "confirmed"), ("", "confirmed")])

    def test_confirmed_names_of_all_projects_are_offered_and_compared(self):
        self.create()
        self.upload(a=piece(PART, title("Winterabend"), right("Musik: Karl Muller")),
                    b=piece(PART, title("Herbstlied"), right("Musik: Karl Muller")))
        self.assertEqual(self.recognize()["a.pdf"]["composer"]["status"], "sure")
        self.assertEqual(self.client.get("/projects/Trompete/pieces").json()["names"], [])

        self.client.post("/projects/", json={"name": "Horn", "workflow": "pieces"})
        self.client.post("/projects/Horn/upload",
                         files=[("files", ("c.pdf", piece(PART).tobytes(), "application/pdf"))])
        self.client.put("/projects/Horn/files/c.pdf/piece", json={"composer": "Karl Müller", "arranger": "Änne Probst"})
        self.assertEqual(self.client.get("/projects/Trompete/pieces").json()["names"], ["Änne Probst", "Karl Müller"])
        found = self.pieces()["a.pdf"]["composer"]
        self.assertEqual((found["value"], found["status"], found["reasons"], found["alternative"]),
                         ("Karl Muller", "unsure", ["similar_name"], "Karl Müller"))
        # Confirmed as it is, the name counts, also for the other pieces.
        self.assertEqual(self.client.post("/projects/Trompete/files/a.pdf/piece/confirmation").json()["composer"]["status"],
                         "confirmed")
        self.assertEqual(self.pieces()["b.pdf"]["composer"]["status"], "sure")

    def test_the_file_name_questions_the_title_without_a_new_recognition(self):
        self.create()
        self.upload(**{"Schöne Zeit Trompete 1": piece(PART, title("Schone Zeit"))})
        found = self.recognize()["Schöne Zeit Trompete 1.pdf"]
        self.assertEqual((found["title"]["value"], found["title"]["status"], found["title"]["alternative"]),
                         ("Schone Zeit", "unsure", "Schöne Zeit"))
        self.assertEqual(found["export_name"], "Schone Zeit.pdf")

    def test_an_unreadable_page_does_not_stop_the_others(self):
        self.create()
        self.upload(a=piece(PART), b=piece(PART))

        def suggest(path, preparation):
            if path.name == "a.pdf":
                raise RuntimeError("broken")
            return PieceSuggestion(title=Suggestion(value="Winterabend", status="sure"))

        with patch("core.piece_recognition.suggest_piece", suggest):
            found = self.recognize()
        self.assertEqual((found["a.pdf"]["title"]["reasons"], found["b.pdf"]["title"]["value"]), (["unreadable"], "Winterabend"))
        self.assertFalse(self.client.get("/projects/Trompete/pieces").json()["running"])

    def test_a_deleted_pdf_takes_its_details_along(self):
        self.create()
        self.upload(a=piece(PART, title("Winterabend")))
        self.enter("a.pdf", title="Herbstlied")
        self.client.request("DELETE", "/projects/Trompete/files", json=["a.pdf"])
        self.assertEqual(list((self.project / ".piece-details").iterdir()), [])
        self.upload(a=piece(PART, title("Winterabend")))
        self.assertEqual(self.pieces()["a.pdf"]["title"]["value"], "")

    def test_reusing_a_project_name_keeps_the_previous_zip_separate_even_after_restart(self):
        self.create()
        self.upload(a=piece(PART))
        self.assertEqual(self.client.post("/projects/Trompete/export", json={"crop": CROP}).status_code, 409)
        first = self.export()
        download = f"/jobs/{first['id']}/download"
        original_zip = self.client.get(download).content
        self.assertEqual(self.client.delete("/projects/Trompete").status_code, 200)
        self.create(workflow="parts")
        api.jobs_db.clear()
        api_jobs.load_jobs()
        self.assertIsNone(self.client.get("/projects/Trompete/processing").json()["job"])
        self.assertEqual(self.client.delete("/projects/Trompete?delete_jobs=true").status_code, 200)
        self.assertEqual(self.client.get(download).content, original_zip)

    def test_two_exports_in_one_second_show_the_last_zip(self):
        self.create()
        self.upload(a=piece(PART))
        with patch("api.datetime") as clock:
            clock.now.side_effect = [datetime(2026, 10, 25, 1, 30, 0, us, tzinfo=timezone.utc) for us in (11000, 36000)]
            self.export()
            self.enter("a.pdf", title="Correction")
            latest = self.export()
        self.assertEqual(self.client.get("/projects/Trompete/processing").json()["job"]["id"], latest["id"])
        self.assertEqual(list(self.unzip(latest)), ["Correction.pdf"])

    def test_zip_holds_one_pdf_per_piece_with_metadata(self):
        self.create()
        self.upload(a=piece(PART, title("Winterabend"), metadata={"title": "Scan_1", "author": "Canon"}, pages=2),
                    b=piece(PART), c=piece(PART, metadata={"title": "Scan_2", "author": "Canon"}))
        before = {path.name: sha256(path.read_bytes()).hexdigest() for path in self.project.glob("*.pdf")}
        self.enter("a.pdf", title="Süße Nacht", composer="Otto Schnee", arranger="Peter Probst")
        self.enter("b.pdf", title="Süße Nacht")
        settings = self.client.get("/projects/Trompete/settings").json()
        self.client.put("/projects/Trompete/settings", json={**settings, "part": {"instrument": "Trompete", "voice": "1"}})
        self.client.put("/projects/Trompete/files/b.pdf/assignment", json={"instrument": "Trompete", "voice": "2"})
        self.assertEqual([item["export_name"] for item in self.pieces().values()],
                         ["Süße Nacht Trompete 1.pdf", "Süße Nacht Trompete 2.pdf", "c.pdf"])

        job = self.export()
        self.assertEqual((job["status"], job["workflow"], job["progress"], job["total"]), ("completed", "pieces", 3, 3))
        self.assertEqual(job["state"], self.client.get("/projects/Trompete/pieces").json()["state"])
        pdfs = self.unzip(job)
        self.assertEqual(sorted(pdfs), ["Süße Nacht Trompete 1.pdf", "Süße Nacht Trompete 2.pdf", "c.pdf"])
        first = pdfs["Süße Nacht Trompete 1.pdf"]
        self.assertEqual((first.metadata["title"], first.metadata["author"]), ("Süße Nacht", "Otto Schnee"))
        self.assertEqual(read_score_metadata(first)["arranger"], "Peter Probst")
        self.assertEqual(len(first), 2)
        self.assertIn("Winterabend", first[0].get_text())  # Not drawn again.
        self.assertEqual(read_score_metadata(pdfs["c.pdf"]), {})
        self.assertEqual({path.name: sha256(path.read_bytes()).hexdigest() for path in self.project.glob("*.pdf")}, before)

        self.enter("c.pdf", title="Herbstlied")
        self.assertNotEqual(job["state"], self.client.get("/projects/Trompete/pieces").json()["state"])

    def test_zip_uses_the_preparation_and_draws_pages_only_if_wanted(self):
        self.create()
        self.upload(a=piece(PART, title("Winterabend")))
        self.enter("a.pdf", title="Winterabend")
        preparation = self.client.get("/projects/Trompete/files/a.pdf/preparation").json()
        self.client.put("/projects/Trompete/files/a.pdf/preparation",
                        json={"revision": preparation["revision"], "plan": {"standard": {"direction": "horizontal"}}})
        plain = self.unzip(self.export())["Winterabend.pdf"]
        self.assertEqual([(page.rect.width, page.rect.height) for page in plain], [(595, 421)] * 2)
        self.assertFalse(plain[0].get_images())
        drawn = self.unzip(self.export(process_pages=True, output_format="A4 Portrait"))["Winterabend.pdf"]
        self.assertEqual(len(drawn), 2)
        self.assertTrue(drawn[0].get_images())
        self.assertEqual(drawn.metadata["title"], "Winterabend")

    def test_a_failed_export_is_reported_and_leaves_no_zip(self):
        self.create()
        self.assertEqual(self.client.post("/projects/Trompete/pieces/export", json={"crop": CROP}).status_code, 422)
        self.upload(a=piece(PART), b=piece(PART))
        with patch("api_jobs.prepared_pdf", side_effect=RuntimeError("broken page")):
            job = self.export()
        self.assertEqual((job["status"], job["error"]), ("failed", "broken page"))
        self.assertEqual(list(self.exports.glob("*.zip")), [])


if __name__ == "__main__":
    unittest.main()
