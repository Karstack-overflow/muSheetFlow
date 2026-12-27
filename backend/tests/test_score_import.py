from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile, ZIP_DEFLATED

import pymupdf as fitz
from fastapi.testclient import TestClient

import api
from core.score_import import read_source, suggest_part


def pdf(header="", subject=""):
    with fitz.open() as doc:
        doc.new_page().insert_text((45, 55), header)
        doc.set_metadata({"title": "Serenade", "subject": subject})
        return doc.tobytes()


def archive(entries):
    buffer = BytesIO()
    with ZipFile(buffer, "w", ZIP_DEFLATED) as out:
        for name, data in entries:
            out.writestr(name, data)
    return buffer.getvalue()


class ScoreImportTests(TestCase):
    def setUp(self):
        root = TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.project = Path(root.name) / "Set"
        self.project.mkdir()
        uploads = patch.object(api, "UPLOAD_DIR", root.name)
        uploads.start()
        self.addCleanup(uploads.stop)
        self.client = TestClient(api.app)

    def upload(self, entries):
        return self.client.post("/projects/Set/upload", files={"files": ("Set.zip", archive(entries))})

    def test_flatten_without_overwriting_and_keep_exact_pdf(self):
        data = pdf()
        entries = [("Flöten/Part.pdf", data), ("Klarinetten/Part.pdf", data), ("info.txt", b"notes")]
        response = self.upload(entries)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(len(response.json()["saved_files"]), 2)
        for name, instrument in [("Part.pdf", "Flöte"), ("Part (2).pdf", "Klarinette")]:
            self.assertEqual((self.project / name).read_bytes(), data)
            record = read_source(self.project, name)
            self.assertEqual(suggest_part(self.project / name, record, "Deutsch")["instrument"], instrument)
        self.assertFalse((self.project / "info.txt").exists())
        self.client.request("DELETE", "/projects/Set/files", json=["Part.pdf"])
        self.assertIsNone(read_source(self.project, "Part.pdf"))

    def test_bad_member_or_budget_rejects_whole_upload(self):
        for name, data in [("../evil.pdf", pdf()), ("/absolute.pdf", pdf()), ("broken.pdf", b"bad")]:
            response = self.upload([("good.pdf", pdf()), (name, data)])
            self.assertEqual(response.status_code, 400)
            self.assertFalse(list(self.project.glob("*.pdf")))
        with patch("core.score_import.MAX_BYTES", 10):
            self.assertEqual(self.upload([("too-big.pdf", pdf())]).status_code, 400)
        self.assertEqual(self.upload([("info.txt", b"no score")]).status_code, 400)

    def test_pdf_and_zip_share_one_upload_budget_in_any_order(self):
        data = pdf("Horn 2")
        single = ("files", ("Single.pdf", data))
        zipped = ("files", ("Set.zip", archive([("Extra.pdf", data)])))
        for files in ([single, zipped], [zipped, single], [single, ("files", ("More.pdf", data))]):
            with self.subTest(first=files[0][1][0]), patch("core.score_import.MAX_BYTES", 2 * len(data) - 1):
                self.assertEqual(self.client.post("/projects/Set/upload", files=files).status_code, 400)
                self.assertEqual(list(self.project.glob("*.pdf")), [])
                self.assertFalse((self.project / ".zip-sources").exists())
        with patch("core.score_import.MAX_BYTES", 2 * len(data)):
            self.assertEqual(self.client.post("/projects/Set/upload", files=[single, zipped]).status_code, 200)

    def test_encrypted_pdf_or_overlong_name_rejects_batch(self):
        with fitz.open() as doc:
            doc.new_page()
            protected = doc.tobytes(encryption=fitz.PDF_ENCRYPT_AES_256, owner_pw="owner", user_pw="reader")
        for bad in (("locked.pdf", protected), ("ö" * 130 + ".pdf", pdf())):
            files = [("files", ("First.pdf", pdf())), ("files", bad)]
            self.assertEqual(self.client.post("/projects/Set/upload", files=files).status_code, 400)
            self.assertEqual(list(self.project.glob("*.pdf")), [])

    def test_folder_only_uses_ocr_for_voice_but_never_overrides_conflicts(self):
        self.upload([("Klarinetten/Part.pdf", pdf())])
        path = self.project / "Part.pdf"
        record = read_source(self.project, path.name)
        part = suggest_part(path, record, "Deutsch", read_scan=lambda: "Clarinet 3 in Bb")
        self.assertEqual((part["instrument"], part["voice"], part["key"]), ("Klarinette", "3", "Bb"))
        conflict = suggest_part(path, record, "Deutsch", read_scan=lambda: "Flute 1")
        self.assertEqual(conflict["assignment_source"], "conflict")

    def test_evidence_and_conflicts(self):
        self.upload([("Klarinetten/Serenade - Klarinette 2.pdf", pdf("Clarinet 2", "Clarinette Sib")),
                     ("Horn/Flöte 1.pdf", pdf("Horn 2"))])
        def suggest(name):
            return suggest_part(self.project / name, read_source(self.project, name), "Deutsch")
        part = suggest("Serenade - Klarinette 2.pdf")
        self.assertEqual((part["instrument"], part["voice"], part["key"]), ("Klarinette", "2", "Bb"))
        self.assertEqual(len(part["evidence"]), 4)
        conflict = suggest("Flöte 1.pdf")
        self.assertEqual(conflict["assignment_source"], "conflict")
        self.assertFalse(conflict["instrument"])
