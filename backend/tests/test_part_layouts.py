"""Group synthetic sets laid out like real band sets.

Publishers head the first page of each part with the work title, composer and part
label. Continuation pages repeat only the label, in the footer or at the top, or
nothing at all. Sets are digital, have an unusable text layer or are phone scans.
"""
import random
import shutil
import unittest
from base64 import b64decode
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np
import pymupdf as fitz
from fastapi.testclient import TestClient
from PIL import Image

import api
from core.voice_split import analyze_pdf_voices

A4 = fitz.paper_rect("a4")


def draw(page, header=(), footer=(), fontsize=16, notes=0, clef=None, staff=0.0):
    for index, line in enumerate(header):
        page.insert_text((50, 40 + index * 22), line, fontsize=fontsize)
    for index, line in enumerate(reversed(footer)):
        page.insert_text((50, page.rect.height - 20 - index * 18), line, fontsize=11)
    for system in range(6):
        y0 = 160 + system * 100
        for line in range(5):
            y = y0 + line * 8
            page.draw_line((50, y), (page.rect.width - 50, y), width=0.8, color=(staff,) * 3)
        # Clef outlines: a treble clef reaches above and below the staff, a bass clef
        # sits in its upper part with two dots.
        if clef == "treble":
            page.draw_line((60, y0 - 16), (60, y0 + 44), width=2.5)
            page.draw_circle((60, y0 + 22), 7, width=2.5)
        elif clef == "bass":
            page.draw_bezier((54, y0 + 10), (56, y0), (70, y0 - 1), (58, y0 + 26), width=2.5)
            page.draw_circle((74, y0 + 4), 1.8, fill=(0, 0, 0))
            page.draw_circle((74, y0 + 12), 1.8, fill=(0, 0, 0))
    # Note heads that differ between parts: one melody per seed.
    melody = random.Random(notes)
    heads, stems = page.new_shape(), page.new_shape()
    for system in range(6):
        for x in range(90, int(page.rect.width) - 60, 14):
            y = 152 + system * 100 + melody.randrange(13) * 4
            heads.draw_circle((x, y), 4)
            stems.draw_line((x + 4, y), (x + 4, y - 26))
    heads.finish(fill=(0, 0, 0), color=None)
    stems.finish(width=1.2)
    heads.commit()
    stems.commit()


def make_set(path, rows):
    """rows: dicts with header, footer, notes (a melody seed), clef, layer ('text', 'scan'
    or 'garbled'), staff (the gray of its lines, 0 is black), size, turn and shift (the offset of a scan in points)."""
    with fitz.open() as pdf:
        for row in rows:
            width, height = row.get("size", (A4.width, A4.height))
            turn = row.get("turn", 0)
            # A card scanned sideways lies on a page of swapped size.
            page = pdf.new_page(width=height, height=width) if turn else pdf.new_page(width=width, height=height)
            if row.get("layer", "text") == "text":
                draw(page, row.get("header", ()), row.get("footer", ()), notes=row.get("notes", 0),
                     clef=row.get("clef"), staff=row.get("staff", 0.0))
                continue
            with fitz.open() as scratch:
                source = scratch.new_page(width=width, height=height)
                draw(source, row.get("header", ()), row.get("footer", ()), fontsize=22,
                     notes=row.get("notes", 0), clef=row.get("clef"), staff=row.get("staff", 0.0))
                pixmap = source.get_pixmap(dpi=150, colorspace=fitz.csGRAY)
            dx, dy = row.get("shift", (0, 0))
            page.insert_image(page.rect + (dx, dy, dx, dy), pixmap=pixmap, rotate=turn)
            if row["layer"] == "garbled":
                # Fonts embedded without a character map yield control codes only.
                page.insert_text((50, 40), "\x01\x02\x03\x04 \x05\x06\x07\x08", fontsize=16, render_mode=3)
        pdf.save(path)


def analyze(rows, ocr=None):
    with TemporaryDirectory() as directory:
        path = Path(directory) / "set.pdf"
        make_set(path, rows)
        if ocr is None:
            return analyze_pdf_voices(str(path), "English", include_thumbnails=False)
        with patch("core.voice_split._ocr_margin", return_value=(ocr, ocr)) as reader:
            result = analyze_pdf_voices(str(path), "English", include_thumbnails=False)
            result["ocr_calls"] = reader.call_count
            return result


def labels(result):
    return [(g["pages"], g["instrument"], g["voice"], g["key"], g["needs_review"]) for g in result["groups"]]


def first(label, title="Harbour Parade"):
    return {"header": [title, label, "Music: A. Example"], "footer": ["(c) Example Music"]}


class PartLayoutTests(unittest.TestCase):
    def test_label_in_the_footer_of_continuation_pages(self):
        result = analyze([
            first("Flute 1"), {"header": ["Misterioso"], "footer": ["Flute 1"]},
            first("Bb Clarinet 2"), {"footer": ["Bb Clarinet 2"]},
            first("Bb Bass 2 (2. Tuba in Bb)"), {"footer": ["Bb Bass 2"]},
        ])
        self.assertEqual(labels(result), [
            ([0, 1], "Flute", "1", "", False),
            ([2, 3], "Clarinet", "2", "Bb", False),
            ([4, 5], "Tuba", "2", "Bb", False),
        ])
        self.assertEqual([g["inferred_pages"] for g in result["groups"]], [[], [], []])

    def test_pages_without_the_title_continue_the_part(self):
        result = analyze([
            first("Horn F I & III"), {"header": ["Horn F I&II", "repeat freely"]},
            first("Oboe"), {},
            first("Trumpet 1"), first("Trumpet 2"),
        ])
        self.assertEqual(labels(result), [
            ([0, 1], "Horn", "1+3", "F", True),
            ([2, 3], "Oboe", "", "", False),
            ([4], "Trumpet", "1", "", False),
            ([5], "Trumpet", "2", "", False),
        ])
        self.assertEqual(result["groups"][1]["inferred_pages"], [3])

        self.assertIn("conflicting_voice", result["groups"][0]["review_reasons"])

    def test_numbered_pages_must_agree_on_format_and_total(self):
        for later in ({"header": ["Page 2/2"], "size": (842, 595)}, {"header": ["Page 2/3"]}):
            with self.subTest(later=later):
                result = analyze([{"header": ["Harbour Parade", "Horn I in F", "Page 1/2"]},
                                  later, first("Oboe")])
                self.assertEqual([g["pages"] for g in result["groups"]], [[0], [1], [2]])
                self.assertTrue(result["groups"][1]["needs_review"])

    def test_a_guessed_number_on_a_numbered_continuation_is_not_silently_accepted(self):
        result = analyze([{"header": ["Horn III in F", "Page 1/2"]},
                          {"header": ["Horn IMI F", "Page 2/2"]}])
        self.assertEqual(result["groups"][0]["pages"], [0, 1])
        self.assertIn("uncertain_label", result["groups"][0]["review_reasons"])

    def test_unreadable_first_label_and_conflicting_footer_need_review(self):
        result = analyze([
            first("Flute 1"), {"footer": ["Trombone 1"]},
            {"header": ["Harbour Parade", "Music: A. Example"]}, {"footer": ["Bassoon"]},
            first("Oboe"),
        ])
        self.assertEqual(labels(result), [
            ([0, 1], "Flute", "1", "", True),
            ([2, 3], "Bassoon", "", "", True),
            ([4], "Oboe", "", "", False),
        ])
        # The first page of the bassoon part has no label of its own.
        self.assertEqual(result["groups"][1]["inferred_pages"], [2])

    def test_movement_titles_on_later_pages_do_not_start_a_part(self):
        def opening(label):
            return {"header": ["Dedicated to the Example Wind Band", label,
                               "HARBOUR SUITE Postcards from the Harbour", "Andrea Example"]}

        def later(label):
            return {"header": [label, "Harbour Lights", "Example Waltz"]}

        result = analyze([
            opening("Bb Trumpet 1"), {}, later("Bb Trumpet 1"), {},
            opening("Bb Trumpet 1"), opening("Bb Trumpet 2"), later("Bb Trumpet 2"),
        ])
        self.assertEqual([g["pages"] for g in result["groups"]], [[0, 1, 2, 3], [4], [5, 6]])

    def test_staff_names_mark_a_score_page(self):
        result = analyze([
            {"header": ["Harbour Parade", "Flutes", "Oboes", "Bassoons"]},
            {"header": ["Fl.", "Ob."]},
            first("Flute 1"),
        ])
        self.assertEqual([(g["pages"], g["kind"], g["instrument"]) for g in result["groups"]],
                         [([0, 1], "score", "Full Score"), ([2], "part", "Flute")])
        self.assertTrue(result["groups"][0]["needs_review"])

    def test_parts_without_the_title_start_with_their_heading(self):
        result = analyze([
            first("Flute 1"), {},
            {"header": ["Trombone 1"]}, {},
            {"header": ["Clarinet 1 in Bb", "Page 1/2"]}, {"header": ["Page 2/2"]},
            first("Oboe"),
        ])
        self.assertEqual(labels(result), [
            ([0, 1], "Flute", "1", "", False),
            ([2, 3], "Trombone", "1", "", False),
            ([4, 5], "Clarinet", "1", "Bb", False),
            ([6], "Oboe", "", "", False),
        ])

    def test_repeated_or_guessed_labels_need_review(self):
        # Two prints with one label: a misread part number or, say, treble and bass clef.
        result = analyze([first("Trombone 1"), first("Oboe 1"), {**first("Trombone 1"), "notes": 1},
                          first("Trumpet I u. I in Bb")])
        self.assertEqual([g["needs_review"] for g in result["groups"]], [True, False, True, True])
        self.assertIn("same_label_different_prints", result["groups"][0]["review_reasons"])
        self.assertIn("uncertain_label", result["groups"][3]["review_reasons"])
        self.assertEqual([g["copy"] for g in result["groups"]], [None] * 4)

    def test_reads_the_clef_of_a_pale_print(self):
        result = analyze([
            {**first("Trombone 1"), "clef": "bass", "staff": 0.7},
            {**first("Trumpet 1"), "clef": "treble", "staff": 0.7, "notes": 1},
            {**first("Oboe"), "staff": 0.7, "notes": 2},
        ])
        self.assertEqual([g["clef"] for g in result["groups"]], ["Bass Clef", "Treble Clef", ""])

    def test_unpitched_percussion_gets_no_clef(self):
        result = analyze([
            {**first("Drum Set"), "clef": "bass"},
            {**first("Timpani"), "clef": "bass", "notes": 1},
        ])
        self.assertEqual([(g["instrument"], g["clef"]) for g in result["groups"]],
                         [("Drum Set", ""), ("Timpani", "Bass Clef")])

    def test_copies_of_one_print_are_grouped(self):
        part = [first("Clarinet 1 in Bb"), {"footer": ["Clarinet 1 in Bb"], "notes": 2}]
        result = analyze([*part, *part, *part, first("Clarinet 2 in Bb")])
        self.assertEqual([g["pages"] for g in result["groups"]], [[0, 1], [2, 3], [4, 5], [6]])
        self.assertEqual([g["needs_review"] for g in result["groups"]], [False] * 4)
        self.assertEqual([g["copy"] for g in result["groups"]], [
            {"of": 0, "number": 1, "count": 3},
            {"of": 0, "number": 2, "count": 3},
            {"of": 0, "number": 3, "count": 3},
            None,
        ])
        self.assertEqual(result["duplicate_candidates"], [
            {"groups": [0, 1], "reason": "identical_rendering"},
            {"groups": [0, 2], "reason": "identical_rendering"},
        ])

    def test_reuses_only_identical_scanned_margins_and_never_omits_a_page(self):
        rows = [{"layer": "scan", "footer": [label]} for label in ("Oboe", "Oboe", "Horn 1")]
        # Both unknown headings require their footer. The last page has a different one.
        result = analyze(rows, ocr="")
        self.assertEqual(result["ocr_calls"], 4)
        self.assertEqual([p for g in result["groups"] for p in g["pages"]], [0, 1, 2])
        result = analyze(rows, ocr="Flute 1")
        self.assertEqual(result["ocr_calls"], 2)
        self.assertEqual(result["page_count"], 3)

    def test_unusable_text_layer_is_read_by_ocr(self):
        result = analyze([{"layer": "garbled", "header": ["Flute I & II"]}], ocr="Flute I & II\nTHANK YOU")
        self.assertEqual(labels(result), [([0], "Flute", "1+2", "", False)])
        self.assertEqual(result["ocr_calls"], 1)

    def test_text_layer_of_control_codes_and_a_few_signs_is_read_by_ocr(self):
        # A vector page, as exported by a notation program: no image hints at a scan.
        with TemporaryDirectory() as directory:
            path = Path(directory) / "set.pdf"
            with fitz.open() as pdf:
                page = pdf.new_page(width=A4.width, height=A4.height)
                draw(page)
                page.insert_text((50, 40), "\x01\x02\x03\x04\x05\x06\x07\x06 !\"\x0f\x19\x13\x06 #$%&", render_mode=3)
                pdf.save(path)
            with patch("core.voice_split._ocr_margin", return_value=("Flute I & II",) * 2):
                result = analyze_pdf_voices(str(path), "English", include_thumbnails=False)
        self.assertEqual(labels(result), [([0], "Flute", "1+2", "", False)])

    def test_phone_scans_of_slightly_different_size_continue(self):
        for height, pages in ((868, [[0, 1]]), (920, [[0], [1]])):
            with self.subTest(height=height):
                result = analyze([{"header": ["Flute 1"]}, {"layer": "scan", "size": (A4.width, height)}], ocr="")
                self.assertEqual([g["pages"] for g in result["groups"]], pages)


@unittest.skipUnless(shutil.which("tesseract"), "Tesseract is not installed")
class ScannedSetTests(unittest.TestCase):
    def test_reads_title_labels_and_footer_labels_from_scans(self):
        result = analyze([
            {"layer": "scan", **first("Clarinet 2 in Bb", "Festival March")},
            {"layer": "scan", "size": (A4.width, 860), "footer": ["Clarinet 2 in Bb"]},
            {"layer": "scan", **first("Trombone 1", "Festival March")},
        ])
        self.assertEqual(labels(result), [
            ([0, 1], "Clarinet", "2", "Bb", False),
            ([2], "Trombone", "1", "", False),
        ])

    def test_reads_march_cards_scanned_sideways(self):
        march = {"size": (420, 595), "layer": "scan"}
        result = analyze([
            {**march, "turn": 90, **first("Flute 1", "Festival March")},
            {**march, "turn": 270, **first("Trombone 2", "Festival March")},
            {**march, **first("Oboe", "Festival March")},
        ])
        self.assertEqual(labels(result), [
            ([0], "Flute", "1", "", False),
            ([1], "Trombone", "2", "", False),
            ([2], "Oboe", "", "", False),
        ])

    def test_previews_of_sideways_cards_are_upright(self):
        card = {"size": (420, 595), "layer": "scan", **first("Flute 1", "Festival March")}
        with TemporaryDirectory() as directory, patch.object(api, "UPLOAD_DIR", directory):
            path = Path(directory) / "March" / "set.pdf"
            path.parent.mkdir()
            make_set(path, [card, {**card, "turn": 90}, {**card, "turn": 270}])
            client = TestClient(api.app)
            url = "/projects/March/files/set.pdf"
            analysis = client.post(url + "/analyze-voices").json()
            turns = [turn for group in analysis["groups"] for turn in group["turns"]]
            thumbnails = [b64decode(image.split(",")[1]) for group in analysis["groups"] for image in group["thumbnails"]]
            pages = [client.get(f"{url}/voice-preview/{page}?region=page&turn={turn}").content
                     for page, turn in enumerate(turns)]
        self.assertEqual(turns[0], 0)
        self.assertEqual(sorted(turns), [-1, 0, 1])
        for images in (thumbnails, pages):
            upright, *turned = [np.asarray(Image.open(BytesIO(data)).convert("L").resize((210, 297))) for data in images]
            for image in turned:
                self.assertGreater(np.corrcoef(upright.ravel(), image.ravel())[0, 1], 0.9)

    def test_shifted_scans_are_suggestions_only(self):
        part = {"layer": "scan", **first("Trombone 1", "Festival March")}
        result = analyze([part, {**part, "shift": (3, -2)}, {**part, "notes": 5}])
        self.assertEqual([g["copy"] for g in result["groups"]], [None] * 3)
        self.assertEqual(result["duplicate_candidates"], [{"groups": [0, 1], "reason": "same_print"}])
        self.assertEqual([g["needs_review"] for g in result["groups"]], [True, True, True])

    def test_small_changes_and_annotations_keep_both_versions_for_review(self):
        for mark in ("extra note", "ink"):
            with self.subTest(mark=mark), TemporaryDirectory() as directory:
                path = Path(directory) / "prints.pdf"
                with fitz.open() as doc:
                    for variant in (False, True, True):
                        page = doc.new_page()
                        draw(page, **first("Clarinet 1"))
                        if variant and mark == "ink":
                            page.add_ink_annot([[(110, 130), (123, 148), (137, 130)]])
                        elif variant:
                            page.draw_circle((90, 136), 4, fill=(0, 0, 0))
                    doc.save(path)
                result = analyze_pdf_voices(str(path), "English", include_thumbnails=False)
                a, b, c = result["groups"]
                self.assertIsNone(a["copy"])
                self.assertEqual(b["copy"], {"of": 1, "number": 1, "count": 2})
                self.assertEqual(c["copy"]["of"], 1)
                self.assertTrue(a["needs_review"] and b["needs_review"])
                self.assertEqual(result["duplicate_candidates"], [
                    {"groups": [0, 1], "reason": "same_print"},
                    {"groups": [1, 2], "reason": "identical_rendering"},
                ])

    def test_reads_the_clef_of_parts_with_one_label(self):
        result = analyze([
            {**first("Trombone 1"), "clef": "bass"},
            {**first("Trombone 1"), "clef": "treble", "notes": 1},
            {"layer": "scan", **first("Trombone 2", "Festival March"), "clef": "treble"},
            {"layer": "scan", **first("Trombone 2", "Festival March"), "clef": "bass", "notes": 1},
        ])
        self.assertEqual([(g["pages"], g["clef"]) for g in result["groups"]], [
            ([0], "Bass Clef"), ([1], "Treble Clef"), ([2], "Treble Clef"), ([3], "Bass Clef"),
        ])
        # Treble and bass clef versions of one part are no misread duplicate.
        self.assertEqual([g["needs_review"] for g in result["groups"]], [False, True, False, True])
        self.assertEqual([g["copy"] for g in result["groups"]], [None] * 4)


if __name__ == "__main__":
    unittest.main()
