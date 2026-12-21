from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import pymupdf as fitz

from core.voice_split import split_pdf_by_groups


class SplitPdfMetadataTests(unittest.TestCase):
    def test_copies_title_and_author_to_each_voice(self):
        title = "Synthetische Suite für Bläser"
        author = "Camille Noël"
        with TemporaryDirectory() as directory:
            source = Path(directory) / "score.pdf"
            with fitz.open() as document:
                for number in range(1, 4):
                    page = document.new_page()
                    page.insert_text((72, 72), f"Synthetic page {number}")
                document.set_metadata({"title": title, "author": author})
                document.save(source)
            original_bytes = source.read_bytes()

            filenames = split_pdf_by_groups(
                str(source),
                [
                    {"name": "Clarinet 1", "pages": [2, 0]},
                    {"name": "Horn", "pages": [1]},
                ],
                directory,
                source.name,
            )

            self.assertEqual(filenames, ["score_Clarinet 1.pdf", "score_Horn.pdf"])
            expected_pages = [
                ["Synthetic page 3", "Synthetic page 1"],
                ["Synthetic page 2"],
            ]
            for filename, pages in zip(filenames, expected_pages):
                with self.subTest(filename=filename):
                    with fitz.open(Path(directory) / filename) as voice:
                        self.assertEqual(voice.metadata["title"], title)
                        self.assertEqual(voice.metadata["author"], author)
                        self.assertEqual([p.get_text().strip() for p in voice], pages)
            self.assertEqual(source.read_bytes(), original_bytes)

    def test_leaves_missing_fields_empty(self):
        for metadata in ({}, {"title": "Solo"}, {"author": "Example author"}):
            with self.subTest(metadata=metadata), TemporaryDirectory() as directory:
                source = Path(directory) / "score.pdf"
                with fitz.open() as document:
                    document.new_page()
                    if metadata:
                        document.set_metadata(metadata)
                    document.save(source)

                filenames = split_pdf_by_groups(
                    str(source), [{"name": "Solo", "pages": [0]}], directory, source.name
                )

                self.assertEqual(filenames, ["score_Solo.pdf"])
                with fitz.open(Path(directory) / filenames[0]) as voice:
                    self.assertEqual(voice.metadata["title"], metadata.get("title", ""))
                    self.assertEqual(voice.metadata["author"], metadata.get("author", ""))
