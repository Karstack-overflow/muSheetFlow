"""Plan one flat folder per register and reuse the plan when writing the ZIP."""
from collections import defaultdict
from hashlib import sha256
import json
import os
from pathlib import Path
import re
from string import Formatter
from tempfile import TemporaryDirectory
import unicodedata
from zipfile import ZIP_DEFLATED, ZipFile

import pymupdf as fitz
from pydantic import BaseModel, Field

from core.project_files import pdf_filename
from core.score_metadata import read_score_metadata, write_score_metadata

DEFAULT_FILENAME = "{title} - {instrument} {voice}.pdf"
FILE_FIELDS = {"title", "composer", "arranger", "instrument", "register", "voice", "key", "clef", "archive_id"}
FOLDER_FIELDS = {"register", "title", "composer", "arranger", "archive_id"}
METADATA_FIELDS = ("title", "composer", "arranger", "publisher")
_FORBIDDEN = re.compile(r'[<>:"/\\|?*\x00-\x1f\x7f]')
_SEPARATORS = " .-_–—,;:|"
_RESERVED = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)), *(f"lpt{i}" for i in range(1, 10))}


class VoiceAssignment(BaseModel):
    instrument: str = Field(default="Unknown", max_length=200)
    voice: str = Field(default="", max_length=50)
    key: str = Field(default="", max_length=30)
    clef: str = Field(default="", max_length=50)


class WorkDetails(BaseModel):
    """Details of the work kept in the project settings, ahead of any export."""
    title: str = Field(default="", max_length=500)
    composer: str = Field(default="", max_length=500)
    arranger: str = Field(default="", max_length=500)
    publisher: str = Field(default="", max_length=500)
    archive_id: str = Field(default="", max_length=120)


def load_work_details(project_dir) -> WorkDetails:
    if project_dir is None:
        return WorkDetails()
    try:
        return WorkDetails.model_validate_json((Path(project_dir) / "settings.json").read_bytes())
    except (OSError, ValueError):
        return WorkDetails()


class PackageOptions(BaseModel):
    filename_template: str = Field(default=DEFAULT_FILENAME, max_length=240)
    folder_template: str = Field(default="{register}", max_length=240)
    registers: dict[str, str] = Field(default_factory=dict)
    default_register: str = Field(default="Unassigned", max_length=120)
    title: str | None = Field(default=None, max_length=500)
    composer: str | None = Field(default=None, max_length=500)
    arranger: str | None = Field(default=None, max_length=500)
    publisher: str | None = Field(default=None, max_length=500)
    archive_id: str = Field(default="", max_length=120)
    original_filename: str | None = None


class PackageRequest(BaseModel):
    assignments: dict[str, VoiceAssignment | str]
    options: PackageOptions = Field(default_factory=PackageOptions)
    preview_id: str | None = None


def normalize_export_key(value: str) -> str:
    """Use Bb for B-flat aliases and preserve empty or custom transpositions."""
    value = value.strip()
    return "Bb" if value.casefold() in {"b", "bb", "b♭"} else value


def _key(value):
    return unicodedata.normalize("NFKC", value).casefold()


def safe_component(text, fallback):
    text = _FORBIDDEN.sub("_", unicodedata.normalize("NFKC", text))
    text = " ".join(text.split()).strip(_SEPARATORS)
    text = text.encode("utf-8")[:200].decode("utf-8", errors="ignore").rstrip(_SEPARATORS)
    if text.split(".")[0].casefold() in _RESERVED:
        text = "_" + text
    return text or fallback


def _template_parts(template, allowed):
    template = unicodedata.normalize("NFKC", template)
    if not template.strip() or template.strip() in (".", ".."):
        raise ValueError("A filename or folder template is required")
    parts = list(Formatter().parse(template))
    for literal, field, spec, conversion in parts:
        if _FORBIDDEN.search(literal):
            raise ValueError("Templates must describe a single filename or folder")
        if field is not None and (field not in allowed or spec or conversion):
            raise ValueError(f"Unsupported template field: {field}")
    return parts


def check_templates(filename_template, folder_template):
    """Raise ValueError for templates no ZIP could be made with."""
    _template_parts(filename_template, FILE_FIELDS)
    _template_parts(folder_template, FOLDER_FIELDS)


def _render(parts, values, fallback):
    missing = "\x00"
    text = "".join(
        literal + ((safe_component(values[field], "") or missing) if field else "")
        for literal, field, _, _ in parts
    )
    text = re.sub(r"\([\s\x00]*\)|\[[\s\x00]*\]", missing, text)
    delimiter = r"[ \t]*[-–—_,.;:|][ \t]*"
    text = re.sub(rf"({delimiter})(?:[ \t]*\x00[ \t]*{delimiter})+", r"\1", text)
    text = text.replace(missing, "")
    return safe_component(text, fallback)


def _local_pdf(directory, filename):
    if not pdf_filename(filename):
        raise ValueError("A PDF filename is required")
    path = directory / filename
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"PDF is unavailable: {filename}")
    return path


def _is_filename_title(title, project_dir):
    """Scanners embed the file name as the title; parts split from that file start with it."""
    if project_dir is None or not Path(project_dir).is_dir():
        return False
    title = _key(title.removesuffix(".pdf"))
    stems = (_key(path.stem) for path in Path(project_dir).iterdir() if pdf_filename(path.name))
    return any(stem == title or stem.startswith(f"{title}_") for stem in stems)


# Scanning programs enter themselves as the author, for example "TIFF/PDF Convert Library".
_SOFTWARE_AUTHOR = re.compile(
    r"\b(?:pdf|tiff?|scan(?:s|ner|ned)?|convert(?:er)?|software|acrobat|adobe|ghostscript|microsoft)\b", re.IGNORECASE)


def metadata_defaults(project_title, job_dir, project_dir, filenames):
    available = defaultdict(set)
    for filename in filenames:
        with fitz.open(_local_pdf(job_dir, filename)) as pdf:
            for key, value in read_score_metadata(pdf).items():
                available[key].add(value)
    available["title"] = {title for title in available["title"] if not _is_filename_title(title, project_dir)}
    available["composer"] = {name for name in available["composer"] if not _SOFTWARE_AUTHOR.search(name)}
    defaults = {key: next(iter(available[key])) if len(available[key]) == 1 else ""
                for key in METADATA_FIELDS}
    # What the librarian entered in the project outweighs metadata embedded in the PDFs.
    details = load_work_details(project_dir).model_dump(include=set(METADATA_FIELDS))
    entered = {key: value.strip() for key, value in details.items() if value.strip()}
    defaults.update(entered)
    defaults["title"] = defaults["title"] or project_title
    return defaults, [key for key in METADATA_FIELDS if len(available[key]) > 1 and key not in entered]


def _with_suffix(stem, suffix):
    budget = 240 - len(suffix.encode("utf-8"))
    stem = stem.encode("utf-8")[:budget].decode("utf-8", errors="ignore").rstrip()
    return stem + suffix


def unique_stems(entries, fields):
    """Make the "stem" of every entry unique: by the first of the fields that tells them apart, or by a number."""
    for field in fields:
        groups = defaultdict(list)
        for entry in entries:
            groups[_key(entry["stem"])].append(entry)
        for collision in groups.values():
            if len({_key(e[field]) for e in collision}) > 1:
                for entry in collision:
                    value = safe_component(entry[field], "")
                    if value and not _key(entry["stem"]).endswith(" " + _key(value)):
                        entry["stem"] = _with_suffix(entry["stem"], f" {value}")
    reserved = {_key(entry["stem"]) for entry in entries}
    used = set()
    for entry in entries:
        stem = candidate = entry["stem"]
        suffix = 2
        if _key(candidate) in used:
            while True:
                candidate = _with_suffix(stem, f" ({suffix})")
                if _key(candidate) not in used and _key(candidate) not in reserved:
                    break
                suffix += 1
        used.add(_key(candidate))
        entry["stem"] = candidate


def _checksum(stream, destination=None):
    digest = sha256()
    for chunk in iter(lambda: stream.read(1024 * 1024), b""):
        digest.update(chunk)
        if destination is not None:
            destination.write(chunk)
    return digest.hexdigest()


def build_export_plan(project_title, job_dir, project_dir, request):
    if not request.assignments:
        raise ValueError("Select at least one voice to export")
    options = request.options
    defaults, conflicts = metadata_defaults(project_title, job_dir, project_dir, request.assignments)
    metadata = {}
    for key in METADATA_FIELDS:
        supplied = getattr(options, key)
        metadata[key] = defaults[key] if supplied is None else supplied.strip()
    metadata["title"] = metadata["title"] or project_title
    register_map = {_key(name.strip()): register.strip() for name, register in options.registers.items()}
    filename_template = options.filename_template.strip()
    if filename_template.lower().endswith(".pdf"):
        filename_template = filename_template[:-4]
    filename_parts = _template_parts(filename_template, FILE_FIELDS)
    filename_fields = {field for _, field, _, _ in filename_parts}
    has_work = "title" in filename_fields or ("archive_id" in filename_fields and options.archive_id.strip())
    if "instrument" not in filename_fields or not has_work:
        raise ValueError("Filename template requires an instrument and a title or a populated archive ID")
    folder_parts = _template_parts(options.folder_template, FOLDER_FIELDS)
    # The manifest names the project PDF of every part, so the librarian can tell
    # which version went into the ZIP. The job's PDFs have generated names.
    try:
        results = json.loads((Path(job_dir) / "results.json").read_text(encoding="utf-8"))
        project_files = {r["temp_file"]: r["original_filename"] for r in results}
    except (OSError, ValueError, TypeError, KeyError):
        project_files = {}
    entries = []
    folder_owners = {}
    register_folders = {}
    for filename, assignment in request.assignments.items():
        if isinstance(assignment, str):
            assignment = VoiceAssignment(instrument=assignment)
        voice = {key: value.strip() for key, value in assignment.model_dump().items()}
        voice["instrument"] = voice["instrument"] or "Unknown"
        voice["key"] = normalize_export_key(voice["key"])
        register = register_map.get(_key(voice["instrument"])) or options.default_register.strip() or "Unassigned"
        fields = {**voice, **metadata, "register": register, "archive_id": options.archive_id}
        register_key = _key(register)
        folder = register_folders.get(register_key)
        if folder is None:
            folder = _render(folder_parts, fields, "Unassigned")
            register_folders[register_key] = folder
        if folder_owners.setdefault(_key(folder), register_key) != register_key:
            raise ValueError("The folder template puts distinct registers into the same folder")
        entries.append({
            **voice, "register": register, "source": filename,
            "project_file": project_files.get(filename), "folder": folder,
            "stem": _render(filename_parts, fields, "Voice"),
        })
    # File names must be unique across the full export, including different registers.
    requested = {entry["source"]: entry["stem"] for entry in entries}
    unique_stems(entries, ("key", "clef"))
    renamed = [e["source"] for e in entries if e["stem"] != requested[e["source"]]]
    for entry in entries:
        entry["path"] = f"{entry.pop('folder')}/{entry.pop('stem')}.pdf"

    original = None
    if options.original_filename:
        if project_dir is None:
            raise ValueError("The original project no longer exists")
        original_file = _local_pdf(project_dir, options.original_filename)
        # Keep ancillary files at the root. Register folders contain only voices.
        original_path = safe_component(original_file.stem, "Original") + " - Original.pdf"
        with original_file.open("rb") as stream:
            original = {"source": original_file.name, "path": original_path, "sha256": _checksum(stream)}
    root_files = {"manifest.json"}
    if original is not None:
        root_files.add(_key(original["path"]))
    if root_files.intersection(folder_owners):
        raise ValueError("A register folder conflicts with a root file in the export")

    manifest = {
        "version": 1, "metadata": metadata, "archive_id": options.archive_id.strip(),
        "voices": entries, "original": original,
    }
    payload = json.dumps(manifest, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return {
        "renamed_sources": renamed,
        "manifest": manifest, "preview_id": sha256(payload).hexdigest(),
        "metadata_conflicts": [key for key in conflicts if getattr(options, key) is None],
    }


def write_export_zip(output, job_dir, project_dir, manifest):
    with TemporaryDirectory(dir=output.parent) as directory:
        staged = Path(directory) / "package.zip"
        with ZipFile(staged, "w", ZIP_DEFLATED) as archive:
            for voice in manifest["voices"]:
                with fitz.open(_local_pdf(job_dir, voice["source"])) as pdf:
                    write_score_metadata(pdf, manifest["metadata"], voice["instrument"])
                    archive.writestr(voice["path"], pdf.tobytes())
            if manifest["original"]:
                original = manifest["original"]
                source = _local_pdf(project_dir, original["source"])
                with source.open("rb") as stream, archive.open(original["path"], "w") as entry:
                    if _checksum(stream, entry) != original["sha256"]:
                        raise ValueError("Original PDF changed after the preview")
            archive.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
        # Staging in the export directory makes replacement atomic.
        os.replace(staged, output)
