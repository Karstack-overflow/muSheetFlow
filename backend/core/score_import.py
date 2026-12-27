"""Import pre-sorted parts without extracting archive paths into the project."""
import json
import os
import re
import stat
import zlib
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from zipfile import BadZipFile, ZipFile, ZIP_DEFLATED, ZIP_STORED

import pymupdf as fitz

from core.mapping import load_mapping
from core.part_labels import read_label
from core.project_files import pdf_filename, project_voice_lock, save_uploaded_pdf
from core.voice_assignments import file_digest

MAX_ENTRIES = 2000
MAX_BYTES = 512 * 1024 * 1024


def source_path(project, name):
    return Path(project) / ".zip-sources" / f"{name}.json"


def read_source(project, name):
    path = source_path(project, name)
    if not path.is_file():
        return None
    record = json.loads(path.read_text(encoding="utf-8"))
    return record if record["digest"] == file_digest(Path(project) / name) else None


def _entries(archive):
    if len(archive.infolist()) > MAX_ENTRIES:
        raise ValueError("Too many ZIP entries")
    count = 0
    for entry in archive.infolist():
        path = PurePosixPath(entry.filename)
        if (path.is_absolute() or ".." in path.parts or "\\" in entry.filename
                or ":" in entry.filename or entry.orig_filename != entry.filename
                or stat.S_ISLNK(entry.external_attr >> 16)):
            raise ValueError("Unsafe ZIP entry")
        if entry.is_dir() or any(p.startswith(".") or p == "__MACOSX" for p in path.parts):
            continue
        if not pdf_filename(path.name):
            continue
        if entry.flag_bits & 1 or entry.compress_type not in (ZIP_STORED, ZIP_DEFLATED):
            raise ValueError("Encrypted or unsupported ZIP member")
        count += 1
        yield entry, path
    if not count:
        raise ValueError("No PDFs found in ZIP")


def _stage_zip(upload, staging, reserved, budget):
    with ZipFile(upload.file) as archive:
        for entry, path in _entries(archive):
            if entry.file_size > budget or len(path.name.encode()) > 220:
                raise ValueError("ZIP size or filename limit exceeded")
            name = path.name
            number = 1
            while name.casefold() in reserved:
                number += 1
                name = f"{path.stem} ({number}).pdf"
            reserved.add(name.casefold())
            target = staging / name
            with archive.open(entry) as stream:
                budget -= save_uploaded_pdf(stream, target, limit=budget)
            record = {"archive": upload.filename, "path": str(path), "digest": file_digest(target)}
            sidecar = source_path(staging, name)
            sidecar.parent.mkdir(exist_ok=True)
            sidecar.write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")
    return budget


def import_files(project, uploads):
    """Stage the whole request. Link only complete files and roll back on collisions."""
    with project_voice_lock(project, replacing=True), TemporaryDirectory(dir=project) as temp:
        staging = Path(temp)
        reserved = {p.name.casefold() for p in project.iterdir()}
        budget = MAX_BYTES
        for upload in uploads:
            name = upload.filename or ""
            if pdf_filename(name):
                if name.casefold() in reserved:
                    raise FileExistsError(name)
                reserved.add(name.casefold())
                if len(name.encode()) > 220:
                    raise ValueError("PDF filename limit exceeded")
                budget -= save_uploaded_pdf(upload.file, staging / name, limit=budget)
            elif name.lower().endswith(".zip"):
                try:
                    budget = _stage_zip(upload, staging, reserved, budget)
                except (BadZipFile, EOFError, NotImplementedError, zlib.error) as exc:
                    raise ValueError("Invalid ZIP") from exc
            else:
                raise ValueError("Expected PDF or ZIP")

        names = [p.name for p in staging.iterdir() if p.is_file()]
        published = []
        try:
            for name in names:
                sidecar = source_path(staging, name)
                if sidecar.exists():
                    target = source_path(project, name)
                    target.parent.mkdir(exist_ok=True)
                    os.link(sidecar, target)
                    published.append(target)
                os.link(staging / name, project / name)
                published.append(project / name)
        except OSError:
            for path in reversed(published):
                path.unlink(missing_ok=True)
            raise
        return sorted(names)


def suggest_part(pdf, source, language, *, read_scan=None):
    """Combine compatible evidence only. Never infer a part number from a register index."""
    path = PurePosixPath(source["path"])
    with fitz.open(pdf) as doc:
        page = doc[0]
        header = page.get_text(clip=page.rect * fitz.Matrix(1, 0.22))
        evidence = [
            ("metadata", doc.metadata.get("subject") or doc.metadata.get("keywords") or ""),
            ("text", header),
            ("filename", re.split(r"\s+[-–—]\s+", path.stem.replace("_", " "))[-1]),
            ("folder", re.sub(r"^\d+[ ._-]+", "", path.parent.name)),
        ]

    mapping = load_mapping()
    found = []

    def add_label(origin, text):
        label = read_label(text.splitlines(), language, mapping)
        if label:
            fields, doubtful = label
            found.append({"origin": origin, "label": " ".join(filter(None, fields)),
                          "fields": fields, "doubtful": doubtful})

    for origin, text in evidence:
        add_label(origin, text)
    # A register folder alone cannot tell us which part is on a scanned page.
    raw = ""
    if read_scan and not any(item["origin"] in ("metadata", "text") or item["fields"][1] for item in found):
        raw = read_scan()
        add_label("ocr", raw)
    result = {"zip_path": source["path"], "archive": source["archive"], "raw_ocr": raw,
              "evidence": found, "label_text": evidence[2][1], "assignment_source": "ocr",
              "instrument": "", "voice": "", "key": ""}
    if found:
        conflict = any(item["doubtful"] for item in found)
        for index, field in enumerate(("instrument", "voice", "key")):
            values = {item["fields"][index] for item in found if item["fields"][index]}
            conflict |= len(values) > 1
            result[field] = next(iter(values)) if len(values) == 1 else ""
        if conflict:
            result.update(instrument="", voice="", key="")
        result["assignment_source"] = "conflict" if conflict else found[0]["origin"]
    return result
