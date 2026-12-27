from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

import pymupdf as fitz

from core.export_package import PackageOptions, PackageRequest, VoiceAssignment, build_export_plan, write_export_zip
from core.score_metadata import read_score_metadata, write_score_metadata


class ExportPackageTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.job = self.root / "job"
        self.project = self.root / "project"
        self.job.mkdir()
        self.project.mkdir()

    def make_pdf(self, path, metadata=None):
        with fitz.open() as pdf:
            page = pdf.new_page()
            page.insert_text((30, 40), "Synthetic part")
            if metadata:
                write_score_metadata(pdf, metadata)
            pdf.save(path)

    def test_preview_matches_zip_metadata_and_original(self):
        original = self.project / "score.pdf"
        first = self.job / "a.pdf"
        second = self.job / "b.pdf"
        self.make_pdf(original)
        self.make_pdf(first, {"title": "Suite", "composer": "Embedded", "arranger": "Émile", "publisher": "Example & Co."})
        self.make_pdf(second, {"title": "Suite", "composer": "Embedded"})
        request = PackageRequest(
            assignments={
                first.name: VoiceAssignment(instrument="Clarinet", voice="2", key="Bb", clef="Treble"),
                second.name: VoiceAssignment(instrument="Horn", voice="1", key="F"),
            },
            options=PackageOptions(
                composer="Reviewed", registers={"Clarinet": "Woodwinds", "Horn": "Brass"},
                original_filename=original.name,
            ),
        )
        plan = build_export_plan("Project name", self.job, self.project, request)
        manifest = plan["manifest"]
        self.assertEqual(plan, build_export_plan("Project name", self.job, self.project, request))
        paths = ["Woodwinds/Suite - Clarinet 2.pdf", "Brass/Suite - Horn 1.pdf"]
        self.assertEqual([entry["path"] for entry in manifest["voices"]], paths)
        self.assertEqual(manifest["original"]["sha256"], sha256(original.read_bytes()).hexdigest())
        inputs = [file.read_bytes() for file in (original, first, second)]
        package = self.root / "test.zip"
        write_export_zip(package, self.job, self.project, manifest)
        with ZipFile(package) as archive:
            self.assertEqual(archive.namelist(), [*paths, "score - Original.pdf", "manifest.json"])
            self.assertEqual(json.loads(archive.read("manifest.json")), manifest)
            self.assertEqual(archive.read("score - Original.pdf"), inputs[0])
            with fitz.open(stream=archive.read(paths[0]), filetype="pdf") as pdf:
                self.assertEqual(pdf.metadata["subject"], "Clarinet")
                self.assertEqual(read_score_metadata(pdf),
                                 {"title": "Suite", "composer": "Reviewed",
                                  "arranger": "Émile", "publisher": "Example & Co."})
        self.assertEqual([file.read_bytes() for file in (original, first, second)], inputs)
        original.write_bytes(b"Changed after preview")
        package_bytes = package.read_bytes()
        with self.assertRaisesRegex(ValueError, "changed after"):
            write_export_zip(package, self.job, self.project, manifest)
        self.assertEqual(package.read_bytes(), package_bytes)

    def test_details_entered_in_the_project_outweigh_embedded_metadata(self):
        self.make_pdf(self.job / "part.pdf")
        (self.project / "settings.json").write_text(
            json.dumps({"rotation": 90, "title": "Entered", "composer": " A. Example "}), encoding="utf-8")
        request = PackageRequest(assignments={"part.pdf": VoiceAssignment(instrument="Horn")})
        metadata = build_export_plan("Project", self.job, self.project, request)["manifest"]["metadata"]
        self.assertEqual((metadata["title"], metadata["composer"]), ("Entered", "A. Example"))
        request.options.composer = ""
        metadata = build_export_plan("Project", self.job, self.project, request)["manifest"]["metadata"]
        self.assertEqual(metadata["composer"], "")

    def test_global_collisions_use_key_then_clef_then_number(self):
        assignments = {}
        for count, (name, key, clef) in enumerate([
            ("Horn", "F", "Treble"), ("horn", "Eb", "Treble"), ("Horn", "F", "Bass"),
            ("horn", "F", "Bass"), ("Flute", "C", "Treble"),
        ]):
            filename = f"{count}.pdf"
            self.make_pdf(self.job / filename)
            assignments[filename] = VoiceAssignment(instrument=name, key=key, clef=clef)
        plan = build_export_plan("Suite", self.job, self.project, PackageRequest(assignments=assignments))
        self.assertEqual(plan["renamed_sources"], ["0.pdf", "1.pdf", "2.pdf", "3.pdf"])
        self.assertNotIn("renamed_sources", plan["manifest"])
        self.assertEqual([voice["path"] for voice in plan["manifest"]["voices"]], [
            "Unassigned/Suite - Horn F Treble.pdf",
            "Unassigned/Suite - horn Eb.pdf",
            "Unassigned/Suite - Horn F Bass.pdf",
            "Unassigned/Suite - horn F Bass (2).pdf",
            "Unassigned/Suite - Flute.pdf",
        ])

    def test_key_aliases_are_normalized_before_preview_and_zip(self):
        assignments = {}
        for i, (key, clef) in enumerate([
            ("B", "Treble Clef"), ("B♭", "Treble Clef"), (" bb ", "Treble Clef"),
            ("", ""), ("A", "Treble/Bass"),
        ]):
            filename = f"{i}.pdf"
            self.make_pdf(self.job / filename)
            assignments[filename] = VoiceAssignment(instrument="Clarinet", key=key, clef=clef)
        request = PackageRequest(assignments=assignments, options=PackageOptions(
            filename_template="{title} - {instrument} {key}"
        ))
        plan = build_export_plan("Suite", self.job, self.project, request)
        voices = plan["manifest"]["voices"]
        self.assertEqual([voice["key"] for voice in voices], ["Bb", "Bb", "Bb", "", "A"])
        self.assertEqual([voice["clef"] for voice in voices], ["Treble Clef"] * 3 + ["", "Treble/Bass"])
        paths = [
            "Unassigned/Suite - Clarinet Bb.pdf",
            "Unassigned/Suite - Clarinet Bb (2).pdf",
            "Unassigned/Suite - Clarinet Bb (3).pdf",
            "Unassigned/Suite - Clarinet.pdf",
            "Unassigned/Suite - Clarinet A.pdf",
        ]
        self.assertEqual([voice["path"] for voice in voices], paths)

        package = self.root / "aliases.zip"
        write_export_zip(package, self.job, self.project, plan["manifest"])
        with ZipFile(package) as archive:
            self.assertEqual(archive.namelist(), [*paths, "manifest.json"])
            self.assertEqual(json.loads(archive.read("manifest.json")), plan["manifest"])

    def test_templates_strip_empty_fields_and_reject_invalid_paths(self):
        self.make_pdf(self.job / "part.pdf")
        assignments = {"part.pdf": VoiceAssignment(instrument="Clarinet")}
        request = PackageRequest(assignments=assignments, options=PackageOptions(
            filename_template="{title}_{composer}_{instrument} ({clef}).PDF",
            folder_template="{register} - {arranger}", registers={"Clarinet": "Wood/wind"},
        ))
        plan = build_export_plan("Suite", self.job, self.project, request)
        self.assertEqual(plan["manifest"]["voices"][0]["path"], "Wood_wind/Suite_Clarinet.pdf")
        for field, template in (
            ("filename_template", "{missing}.pdf"), ("filename_template", "{title}/x.pdf"),
            ("filename_template", "{register}.pdf"), ("folder_template", "Root/{register}"),
            ("folder_template", "{voice}"), ("folder_template", "manifest.json"),
        ):
            request = PackageRequest(assignments=assignments, options=PackageOptions(**{field: template}))
            with self.subTest(field=field, template=template), self.assertRaises(ValueError):
                build_export_plan("Suite", self.job, self.project, request)
        with self.assertRaises(ValueError):
            build_export_plan("Suite", self.job, self.project,
                              PackageRequest(assignments={"../part.pdf": "Clarinet"}))

    def test_scanner_titles_that_repeat_a_file_name_are_no_work_title(self):
        self.make_pdf(self.project / "Suite_2_Horn.pdf")
        self.make_pdf(self.project / "Suite_3_Low Brass_Tuba.pdf")
        self.make_pdf(self.job / "a.pdf", {"title": "Suite_2_Horn"})
        self.make_pdf(self.job / "b.pdf", {"title": "Suite_3_Low Brass"})
        request = PackageRequest(assignments={"a.pdf": "Horn", "b.pdf": "Tuba"})
        plan = build_export_plan("Suite in F", self.job, self.project, request)
        self.assertEqual(plan["metadata_conflicts"], [])
        self.assertEqual(plan["manifest"]["metadata"]["title"], "Suite in F")
        # A title of its own still wins over the project name.
        self.make_pdf(self.job / "b.pdf", {"title": "First Suite"})
        plan = build_export_plan("Suite in F", self.job, self.project, request)
        self.assertEqual(plan["manifest"]["metadata"]["title"], "First Suite")

    def test_scanning_software_is_no_composer(self):
        request = PackageRequest(assignments={"a.pdf": "Horn", "b.pdf": "Tuba"})
        self.make_pdf(self.job / "b.pdf", {"composer": "Example TIFF/PDF Convert Library"})
        for author, expected in (("Example TIFF/PDF Convert Library", ""), ("Pat Scanlan", "Pat Scanlan")):
            self.make_pdf(self.job / "a.pdf", {"composer": author})
            plan = build_export_plan("Suite", self.job, self.project, request)
            self.assertEqual(plan["metadata_conflicts"], [])
            self.assertEqual(plan["manifest"]["metadata"]["composer"], expected)

    def test_conflicting_embedded_metadata_requires_an_explicit_value(self):
        self.make_pdf(self.job / "a.pdf", {"title": "Suite", "composer": "Composer A"})
        self.make_pdf(self.job / "b.pdf", {"title": "Suite", "composer": "Composer B"})
        assignments = {"a.pdf": "Horn", "b.pdf": "Clarinet"}
        plan = build_export_plan("Project", self.job, self.project, PackageRequest(assignments=assignments))
        self.assertEqual(plan["metadata_conflicts"], ["composer"])
        resolved = build_export_plan(
            "Project", self.job, self.project,
            PackageRequest(assignments=assignments, options=PackageOptions(composer="Confirmed Composer")),
        )
        self.assertEqual(resolved["metadata_conflicts"], [])
        self.assertEqual(resolved["manifest"]["metadata"]["composer"], "Confirmed Composer")
        self.assertNotEqual(plan["preview_id"], resolved["preview_id"])
