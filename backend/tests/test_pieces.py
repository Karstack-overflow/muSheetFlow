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
from core.piece_split import BookPage, _apply_bookmarks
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

    def test_numbered_book_keeps_whole_pages_and_manual_titles_on_renumbering(self):
        self.create()
        book = piece(PART, title("Morning"), pages=2)
        book[0].insert_text((120, 410), "Another hymn")
        self.upload(Book=book)
        original = (self.project / "Book.pdf").read_bytes()
        path = "/projects/Trompete/files/Book.pdf"
        with patch("core.piece_split.suggest_boundary", side_effect=AssertionError("No song detection")):
            plan = self.client.post(path + "/analyze-book?numbered=true").json()
        self.assertEqual(plan["numbers"], [1, 2])
        for invalid in ([1], [1, 1], [0, 3], [1, 100000]):
            self.assertEqual(self.client.post(path + "/split-book", json={**plan, "numbers": invalid}).status_code, 400)
        cut = [{**plan["pages"][0], "cut": 40}, plan["pages"][1]]
        self.assertEqual(self.client.post(path + "/split-book", json={**plan, "pages": cut}).status_code, 400)
        result = self.client.post(path + "/split-book", json=plan)
        self.assertEqual(result.status_code, 200, result.text)
        first, second = result.json()["created_files"]
        self.assertTrue(all(item["recognized"] for item in self.pieces().values()))
        self.assertEqual(self.pieces()[first]["export_name"], "01 - Kirchenbuch Seite 1.pdf")
        self.enter(second, title="Evening")
        plan["numbers"] = [9, 100]
        self.assertEqual(self.client.post(path + "/split-book", json=plan).status_code, 200)
        self.assertEqual(self.client.post(path + "/analyze-book?numbered=true").json(), plan)
        entries = self.unzip(self.export())
        self.assertEqual(set(entries), {"009 - Kirchenbuch Seite 9.pdf", "100 - Evening.pdf"})
        self.assertIn("Another hymn", entries["009 - Kirchenbuch Seite 9.pdf"][0].get_text())
        self.assertEqual(entries["100 - Evening.pdf"].metadata["title"], "Evening")
        self.enter(second, title="")
        self.assertEqual(self.pieces()[second]["export_name"], "100 - Kirchenbuch Seite 100.pdf")
        self.enter(second, number="12")
        self.assertEqual(self.pieces()[second]["export_name"], "012 - Kirchenbuch Seite 12.pdf")
        self.assertEqual((self.project / "Book.pdf").read_bytes(), original)

    def test_numbered_book_accepts_one_page_and_respects_preparation(self):
        self.create()
        self.upload(Book=piece(PART, title("Morning")))
        path = "/projects/Trompete/files/Book.pdf"
        plan = self.client.post(path + "/analyze-book?numbered=true").json()
        self.assertEqual(self.client.post(path + "/split-book", json=plan).status_code, 200)
        self.client.put(path + "/preparation", json={
            "revision": plan["revision"], "plan": {"standard": {"direction": "horizontal"}},
        })
        self.assertEqual(self.client.post(path + "/split-book", json=plan).status_code, 409)
        updated = self.client.post(path + "/analyze-book?numbered=true").json()
        self.assertEqual(updated["numbers"], [1, 2])

    def test_numbers_go_before_the_title_and_one_pdf_can_hold_everything(self):
        self.create()
        self.upload(a=piece(PART, title("Evening")), b=piece(PART, title("Morning"), pages=2), c=piece(PART, title("Noon")))
        self.client.post("/projects/Trompete/pieces/recognition")
        self.enter("a.pdf", number="10c")
        self.assertEqual(self.client.put("/projects/Trompete/pieces", json={
            "b.pdf": {"number": "2-3", "title": "Sunrise"}, "c.pdf": {"number": "7", "title": ""}}).status_code, 200)
        self.assertEqual({name: item["export_name"] for name, item in self.pieces().items()}, {
            "a.pdf": "10c - Evening.pdf", "b.pdf": "02-03 - Sunrise.pdf", "c.pdf": "07 - Trompete Seite 7.pdf"})
        self.client.post("/projects/Trompete/files/a.pdf/piece/confirmation")
        self.assertEqual(self.pieces()["a.pdf"]["number"], "10c")
        for invalid in ("x", "1 - 2", "../1", "123456"):
            self.assertEqual(self.client.put("/projects/Trompete/files/a.pdf/piece", json={"number": invalid}).status_code, 422)

        entries = self.unzip(self.export(combined_pdf=True))
        self.assertEqual(entries["07 - Trompete Seite 7.pdf"].metadata["title"], "Trompete Seite 7")
        book = entries["Trompete komplett.pdf"]
        self.assertEqual(book.get_toc(), [[1, "02-03 - Sunrise", 1], [1, "07 - Trompete Seite 7", 3], [1, "10c - Evening", 4]])
        self.assertIn("Noon", book[2].get_text())
        self.enter("a.pdf", number="")
        self.assertEqual(self.pieces()["a.pdf"]["export_name"], "Evening.pdf")

    def test_a_list_numbers_the_pieces_and_shows_what_is_missing(self):
        self.create()
        self.upload(a=piece(PART, title("Evening Song")), b=piece(PART, title("Winter Tale")))
        self.client.post("/projects/Trompete/pieces/recognition")
        listed = fitz.open()
        listed.new_page().insert_text((50, 50), "1 Evening Song\n2 Lost March")
        for content, expected in ((listed.tobytes(), 200), ("1 Grüße".encode("cp1252"), 200), (fitz.open().new_page().parent.tobytes(), 422)):
            answer = self.client.post("/projects/Trompete/pieces/list-text", files={"file": ("list", content)})
            self.assertEqual(answer.status_code, expected, answer.text)
        match = self.client.post("/projects/Trompete/pieces/list", json={"text": "1 Evening Song\n2 Lost March"}).json()
        self.assertEqual(match, {"entries": [
            {"number": "1", "title": "Evening Song", "pieces": [{"filename": "a.pdf", "title": "Evening Song"}]},
            {"number": "2", "title": "Lost March", "pieces": []}], "unlisted": ["b.pdf"]})
        self.assertEqual(self.pieces()["a.pdf"]["number"], "")  # Comparing changes nothing.

    def test_listed_titles_are_found_on_later_pages_and_used_to_split(self):
        self.create()
        with piece(PART, title("Evening Song")) as pdf:
            page = pdf.new_page()
            page.insert_text((60, 40), "Quiet Harbour as sung by all", fontsize=9)
            page.insert_text((60, 700), "Written by nobody", fontsize=9)
            self.upload(a=pdf)
        path = "/projects/Trompete/files/a.pdf"
        found = self.client.post(path + "/find-titles", json={"titles": ["Lost March", "Quiet Harbour"]})
        self.assertEqual(found.json(), [{"title": "Quiet Harbour", "pages": [2]}])
        settings = self.client.get("/projects/Trompete/settings").json()
        self.client.put("/projects/Trompete/settings", json={**settings, "piece_list": "1 Evening Song\n2 Quiet Harbour"})
        pages = self.client.post(path + "/analyze-book").json()["pages"]
        self.assertEqual([page["start"] for page in pages], [True, True])

    def book(self, *names, bookmarks=()):
        self.create()
        with fitz.open() as book:
            for name in names:
                book.insert_pdf(piece(PART, title(name, 22, 45), right("Ida Kurz", 80)))
            if bookmarks:
                book.set_toc([[1, text, page] for text, page in bookmarks])
            self.upload(Mappe=book)
        return "/projects/Trompete/files/Mappe.pdf"

    def test_an_unfinished_split_is_kept_until_it_is_done_or_the_layout_changes(self):
        path = self.book("Abendlied", "Morgenlied", "Waldfest")
        review = self.client.post(path + "/analyze-book").json()
        self.assertEqual([page["title"] for page in review["pages"]], ["Abendlied", "Morgenlied", "Waldfest"])
        with patch("api.analyze_book", side_effect=api.analyze_book), patch("core.piece_split.suggest_boundary") as read:
            self.assertEqual(self.client.post(path + "/analyze-book").json(), review)
            read.assert_not_called()  # Reopening does not read the pages again.
        self.assertEqual(self.client.get(path + "/preparation").json()["book_drafts"], [])

        review["pages"][1]["start"] = False
        self.assertEqual(self.client.put(path + "/book-draft", json=review).status_code, 200)
        self.assertEqual(self.client.post(path + "/analyze-book").json(), review)
        self.assertEqual(self.client.get(path + "/preparation").json()["book_drafts"], ["pieces"])
        self.assertIsNotNone(self.client.post(path + "/analyze-book?numbered=true").json()["numbers"])
        self.assertTrue(self.client.post(path + "/analyze-book?fresh=true").json()["pages"][1]["start"])

        self.assertEqual(self.client.put(path + "/book-draft", json={**review, "revision": "old"}).status_code, 409)
        self.client.put(path + "/book-draft", json=review)
        self.assertEqual(self.client.post(path + "/split-book", json=review).status_code, 200)
        self.assertEqual(list((self.project / ".book-drafts").iterdir()), [])
        self.assertEqual(self.client.post(path + "/analyze-book").json(), review)

        revision = self.client.get(path + "/preparation").json()["revision"]
        self.client.put(path + "/book-draft", json=review)
        turned = {"standard": {"rotation": 180}, "exceptions": {}}
        self.assertEqual(self.client.put(path + "/preparation", json={"revision": revision, "plan": turned}).status_code, 200)
        self.assertEqual(self.client.get(path + "/preparation").json()["book_drafts"], [])

    def test_bookmarks_give_boundaries_titles_and_numbers(self):
        path = self.book("Abendlied", "Abendlied", "Morgenlied", "Waldfest",
                         bookmarks=[("02-03 - Abendlied", 1), ("10a Morgenlied", 3), ("Waldfest", 4)])
        review = self.client.post(path + "/analyze-book").json()
        self.assertEqual([(page["start"], page["title"], page["number"]) for page in review["pages"]],
                         [(True, "Abendlied", "2-3"), (False, "", ""), (True, "Morgenlied", "10a"), (True, "Waldfest", "")])
        self.assertEqual(self.client.post(path + "/split-book", json=review).status_code, 200)
        self.assertEqual([piece["number"] for piece in self.pieces().values()], ["2-3", "10a", ""])

    def test_a_bookmark_can_name_both_pieces_of_a_page(self):
        pages = [BookPage(start=True), BookPage(start=True, cut=50)]
        _apply_bookmarks(pages, [(0, 0), (1, 0)], {0: [("1", "Waldfest")], 1: [("2", "Abendlied + Morgenlied")]})
        self.assertEqual((pages[1].title, pages[1].cut_title, pages[1].cut_number), ("Abendlied", "Morgenlied", "2"))

    def test_a_single_bookmark_does_not_join_the_other_pages(self):
        path = self.book("Abendlied", "Morgenlied", "Waldfest", bookmarks=[("Scan", 1)])
        self.assertTrue(all(page["start"] for page in self.client.post(path + "/analyze-book").json()["pages"]))

    def test_files_can_be_numbered_in_the_order_of_the_book(self):
        path = self.book("Waldfest", "Abendlied", "Morgenlied", bookmarks=[("7 Waldfest", 1), ("9 Abendlied", 2)])
        self.client.post(path + "/split-book", json=self.client.post(path + "/analyze-book").json())
        names = {"Mappe_001.pdf": "Waldfest", "Mappe_002.pdf": "Abendlied", "Mappe_003.pdf": "Morgenlied"}
        self.client.put("/projects/Trompete/pieces", json={name: {"title": text} for name, text in names.items()})
        self.assertEqual(self.pieces()["Mappe_001.pdf"]["export_name"], "07 - Waldfest.pdf")
        settings = self.client.get("/projects/Trompete/settings").json()
        self.client.put("/projects/Trompete/settings", json={**settings, "number_pieces": True})
        self.assertEqual([piece["export_name"] for piece in self.pieces().values()],
                         ["01 - Waldfest.pdf", "02 - Abendlied.pdf", "03 - Morgenlied.pdf"])

    def test_book_and_loose_piece_share_one_review_and_zip(self):
        self.create()
        book = piece(PART, title("Morning"), pages=2, metadata={"title": "Collection"})
        book.insert_pdf(piece(PART, title("Evening")))
        self.upload(Book=book, Loose=piece(PART, title("Finale")))
        original = (self.project / "Book.pdf").read_bytes()
        path = "/projects/Trompete/files/Book.pdf"
        review = self.client.post(path + "/analyze-book").json()
        self.assertEqual([page["start"] for page in review["pages"]], [True, False, True])
        self.assertEqual(set(self.pieces()), {"Book.pdf", "Loose.pdf"})
        self.assertEqual((self.project / "Book.pdf").read_bytes(), original)
        self.assertEqual(self.client.post(path + "/split-book", json=review).status_code, 200)
        result = self.recognize()
        self.assertEqual(set(result), {"Book_001.pdf", "Book_002.pdf", "Loose.pdf"})
        self.assertEqual(result["Book_001.pdf"]["title"]["value"], "Morning")
        self.enter("Book_002.pdf", title="Evening Song")
        self.assertEqual(self.client.post(path + "/split-book", json=review).status_code, 200)
        self.assertEqual(self.pieces()["Book_002.pdf"]["title"]["status"], "confirmed")
        entries = self.unzip(self.export())
        self.assertEqual(set(entries), {"Morning.pdf", "Evening Song.pdf", "Finale.pdf"})
        self.assertEqual(len(entries["Morning.pdf"]), 2)
        self.assertEqual(entries["Evening Song.pdf"].metadata["title"], "Evening Song")
        self.assertEqual((self.project / "Book.pdf").read_bytes(), original)

    def test_two_titles_on_one_sheet_and_a_continuation_after_the_cut(self):
        self.create()
        doc = fitz.open()
        page = doc.new_page()
        for y in (70, 140, 210, 390, 460, 530):
            for line in range(5):
                page.draw_line((50, y + line * 6), (540, y + line * 6), width=1)
        page.insert_text((180, 40), "Winter Song", fontsize=18)
        page.insert_text((180, 310), "Summer Song", fontsize=18)
        doc.new_page()
        self.upload(Book=doc)
        path = "/projects/Trompete/files/Book.pdf"
        review = self.client.post(path + "/analyze-book").json()
        cut = review["pages"][0]["cut"]
        self.assertTrue(230 < cut * 8.42 < 290)
        review["pages"][0]["cut"] = 32
        review["pages"][1]["start"] = False
        self.assertEqual(self.client.post(path + "/split-book", json=review).status_code, 200)
        with patch("core.piece_split.suggest_boundary", side_effect=AssertionError("Already reviewed")):
            self.assertEqual(self.client.post(path + "/analyze-book").json(), review)
        self.enter("Book_001.pdf", title="Winter")
        self.enter("Book_002.pdf", title="Summer")
        pieces = self.unzip(self.export())
        self.assertEqual(set(pieces), {"Winter.pdf", "Summer.pdf"})
        self.assertEqual(len(pieces["Summer.pdf"]), 2)
        self.assertAlmostEqual(pieces["Winter.pdf"][0].rect.height, 842 * 0.32, places=3)
        self.assertAlmostEqual(pieces["Summer.pdf"][0].rect.height, 842 * 0.68, places=3)
        self.assertEqual(pieces["Winter.pdf"][0].get_text().strip(), "Winter Song")
        self.assertEqual(pieces["Summer.pdf"][0].get_text().strip(), "Summer Song")
        review["pages"][0]["cut"] = 31
        review["pages"][1]["start"] = True
        self.assertEqual(self.client.post(path + "/split-book", json=review).status_code, 200)
        self.assertEqual(len(self.pieces()), 3)
        self.assertEqual(self.pieces()["Book_001.pdf"]["title"]["value"], "")
        self.assertEqual(len(self.unzip(self.export())), 3)

    def test_book_requires_current_preparation_and_complete_boundaries(self):
        self.create()
        self.upload(Book=piece(PART, title("Morning")))
        path = "/projects/Trompete/files/Book.pdf"
        preparation = self.client.get(path + "/preparation").json()
        current = self.client.put(path + "/preparation", json={
            "revision": preparation["revision"], "plan": {"standard": {"direction": "vertical"}},
        }).json()
        pages = [{"start": True, "cut": 40}, {"start": False}]
        for revision, invalid, status in (
            (preparation["revision"], pages, 409), (current["revision"], pages[:1], 400),
            (current["revision"], [{"start": False}, {"start": True}], 400),
            (current["revision"], [{"start": True, "cut": 100}, {"start": True}], 422),
            (current["revision"], [{"start": True}, {"start": False}], 400),
        ):
            response = self.client.post(path + "/split-book", json={"revision": revision, "pages": invalid})
            self.assertEqual(response.status_code, status, response.text)
        self.assertEqual(set(self.pieces()), {"Book.pdf"})
        result = self.client.post(path + "/split-book", json={"revision": current["revision"], "pages": pages})
        self.assertEqual(result.status_code, 200, result.text)
        with fitz.open(self.project / "Book_002.pdf") as doc:
            self.assertEqual(len(doc), 2)
            self.assertAlmostEqual(doc[0].rect.width, 595 / 2)
            self.assertAlmostEqual(doc[0].rect.height, 842 * 0.6, places=3)
            self.assertEqual(doc[1].rect.height, 842)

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
