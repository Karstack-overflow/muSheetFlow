"""Persist voice assignments confirmed in the split dialog next to the generated PDFs.

Each generated voice PDF has one sidecar in ``.voice-assignments/``. The sidecar
records the confirmed fields and the SHA-256 of the PDF it describes, so a later file
with the same name never inherits a stale confirmation.
"""
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from pydantic import BaseModel, Field

ASSIGNMENT_FIELDS = ("instrument", "voice", "key", "clef")
_UNKNOWN_INSTRUMENTS = {"", "unknown", "unknown_instrument"}


class ConfirmedAssignment(BaseModel):
    instrument: str = Field(default="", max_length=200)
    voice: str = Field(default="", max_length=50)
    key: str = Field(default="", max_length=30)
    clef: str = Field(default="", max_length=50)


def normalize_assignment(value):
    """Return the stripped fields, or None when the instrument is still unresolved."""
    if isinstance(value, BaseModel):
        value = value.model_dump()
    if not isinstance(value, dict):
        return None
    fields = {field: str(value.get(field) or "").strip() for field in ASSIGNMENT_FIELDS}
    if fields["instrument"].casefold() in _UNKNOWN_INSTRUMENTS:
        return None
    return fields


def voice_assignment_path(project_path, filename):
    return Path(project_path) / ".voice-assignments" / f"{filename}.json"


def file_digest(path):
    digest = sha256()
    with open(path, "rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def save_confirmed_assignment(project_path, filename, assignment, source=None, pages=None, *, source_revision=None,
                              source_regions=None):
    fields = normalize_assignment(assignment)
    target = voice_assignment_path(project_path, filename)
    record = {
        "version": 1,
        "assignment": fields,
        "sha256": file_digest(Path(project_path) / filename),
        "source": source,
        "source_revision": source_revision,
        "pages": pages,
    }
    if source_regions is not None:
        record["source_regions"] = source_regions
    target.parent.mkdir(exist_ok=True)
    with NamedTemporaryFile("w", dir=target.parent, delete=False, encoding="utf-8") as staged:
        json.dump(record, staged, ensure_ascii=False, indent=2)
    os.replace(staged.name, target)
    return fields


def load_voice_record(project_path, filename, *, source=None):
    """Read provenance and assignment only for the PDF described by the sidecar."""
    path = voice_assignment_path(project_path, filename)
    try:
        with path.open(encoding="utf-8") as stream:
            record = json.load(stream)
        if source is not None and record.get("source") != source:
            return None
        if record.get("sha256") != file_digest(Path(project_path) / filename):
            return None
    except (OSError, ValueError, AttributeError):
        return None
    return record


def update_confirmed_assignment(project_path, filename, assignment):
    """Change the assignment of a project PDF and keep where its pages came from."""
    record = load_voice_record(project_path, filename) or {}
    return save_confirmed_assignment(
        project_path, filename, assignment, record.get("source"), record.get("pages"),
        source_revision=record.get("source_revision"), source_regions=record.get("source_regions"),
    )


def load_confirmed_assignment(project_path, filename):
    record = load_voice_record(project_path, filename)
    return normalize_assignment(record.get("assignment")) if record else None


def delete_confirmed_assignment(project_path, filename):
    voice_assignment_path(project_path, filename).unlink(missing_ok=True)
