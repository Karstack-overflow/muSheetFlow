from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import pymupdf as fitz

from core.project_files import mark_split_source, pdf_filename, save_uploaded_pdf, split_source_marker


class ProjectFileTests(unittest.TestCase):
    def test_upload_never_overwrites_or_leaves_invalid_pdf(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "Original.PDF"
            with fitz.open() as pdf:
                pdf.new_page()
                data = pdf.tobytes()
            self.assertTrue(pdf_filename(path.name))
            self.assertFalse(pdf_filename("../Original.PDF"))
            self.assertFalse(pdf_filename("..\\Original.PDF"))
            save_uploaded_pdf(BytesIO(data), path)
            with self.assertRaises(FileExistsError):
                save_uploaded_pdf(BytesIO(data), path)
            with self.assertRaises(RuntimeError):
                save_uploaded_pdf(BytesIO(b"invalid"), path.with_name("invalid.pdf"))
            self.assertEqual(list(Path(directory).iterdir()), [path])
            mark_split_source(directory, path.name)
            self.assertTrue(split_source_marker(directory, path.name).is_file())
            self.assertEqual(path.read_bytes(), data)
