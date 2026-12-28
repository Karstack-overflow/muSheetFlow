"""Title, composer and arranger of every PDF in a project where each PDF is a piece of its own.

One sidecar per PDF in ``.piece-details/`` keeps what was recognized apart from what the user
entered, so a new recognition never replaces an entry. It carries the SHA-256 of its PDF: a later
file of the same name starts afresh. The PDFs themselves are never changed.
"""
from contextlib import contextmanager
from functools import lru_cache
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
import threading
from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints

from core.pdf_preparation import ReviewSource, preparation_path
from core.piece_checks import check_field
from core.piece_list import NUMBER
from core.title_recognition import FIELDS, PieceSuggestion, Suggestion

Entry = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]

_writing = threading.Lock()


class PieceEntry(BaseModel):
    """Fields that are left out stay as they are. None returns to the suggestion."""
    title: Entry | None = None
    composer: Entry | None = None
    arranger: Entry | None = None
    # Page or number in the collection, such as "7", "10c" or "26-27". Empty again removes it.
    number: Annotated[str, StringConstraints(
        strip_whitespace=True, pattern=rf"^(?:{NUMBER}(?:-{NUMBER})?)?$")] | None = None


class PieceDetails(BaseModel):
    digest: str
    prefix: str = ""  # Separate from the editable title of a numbered book page.
    revision: str = ""  # Content and preparation the suggestion was read from.
    suggestion: PieceSuggestion = Field(default_factory=PieceSuggestion)
    entered: PieceEntry = Field(default_factory=PieceEntry)

    @property
    def number(self):
        """The number of a book page without its zeros, or the one entered."""
        return self.prefix.removesuffix(" - ").lstrip("0") if self.prefix else self.entered.number or ""

    def value(self, name):
        entered = getattr(self.entered, name)
        return getattr(self.suggestion, name).value if entered is None else entered

    def fields(self, filename, names):
        """Each field as the review list shows it. What the user entered or confirmed counts as such.

        Suggestions are checked against the file name and the names confirmed so far."""
        result = {}
        for name in FIELDS:
            suggestion = getattr(self.suggestion, name)
            confirmed = getattr(self.entered, name) is not None
            if not confirmed and not self.prefix:
                suggestion = check_field(name, suggestion, Path(filename).stem, names)
            result[name] = {
                "value": self.value(name), "status": "confirmed" if confirmed else suggestion.status,
                "reasons": suggestion.reasons, "alternative": suggestion.alternative, "suggested": suggestion.value,
            }
        return {**result, "number": self.number}


def piece_details_path(pdf_path):
    return Path(pdf_path).parent / ".piece-details" / f"{Path(pdf_path).name}.json"


@lru_cache(maxsize=4096)
def _source(path, modified, preparation_modified):
    return ReviewSource.load(path)


def piece_source(path):
    """Content and preparation of a PDF. The review list asks often, so unchanged PDFs are not read again."""
    try:
        prepared = preparation_path(path).stat().st_mtime_ns
    except FileNotFoundError:
        prepared = None
    return _source(path, path.stat().st_mtime_ns, prepared)


def load_piece_details(path):
    digest = piece_source(path).digest
    try:
        details = PieceDetails.model_validate_json(piece_details_path(path).read_bytes())
    except (OSError, ValueError):
        return PieceDetails(digest=digest)
    return details if details.digest == digest else PieceDetails(digest=digest)


@contextmanager
def _changing(path):
    """Recognition and entries change the same file, so one waits for the other."""
    with _writing:
        details = load_piece_details(path)
        yield details
        target = piece_details_path(path)
        target.parent.mkdir(exist_ok=True)
        with NamedTemporaryFile("w", dir=target.parent, delete=False, encoding="utf-8") as staged:
            json.dump(details.model_dump(), staged, ensure_ascii=False, indent=2)
        os.replace(staged.name, target)


def number_book_page(path, number, width, previous=None):
    """Stage page details with the PDF. Renumbering keeps manual entries on identical pages."""
    with _changing(path) as details:
        details.prefix = f"{number:0{width}} - "
        details.revision = piece_source(path).revision
        details.suggestion = PieceSuggestion(
            title=Suggestion(value=f"Kirchenbuch Seite {number}", status="sure"),
            composer=Suggestion(status="sure"), arranger=Suggestion(status="sure"),
        )
        if previous:
            details.entered = previous.entered


def save_piece_entry(path, entry):
    with _changing(path) as details:
        updates = entry.model_dump(exclude_unset=True)
        if details.prefix:
            if updates.get("title") == "":
                updates["title"] = None  # Clearing an optional title restores the page label.
            if (number := updates.pop("number", None)) and number != details.number:
                details.prefix = f"{number.zfill(len(details.prefix) - 3)} - "
                details.suggestion.title.value = f"Kirchenbuch Seite {number}"
        details.entered = details.entered.model_copy(update=updates)
    return details


def confirm_piece(path):
    """Accept every field as it is shown, also an empty one."""
    with _changing(path) as details:
        details.entered = details.entered.model_copy(update={name: details.value(name) for name in FIELDS})
    return details


def save_piece_suggestion(path, revision, suggestion):
    with _changing(path) as details:
        details.revision, details.suggestion = revision, suggestion
    return details


UNREADABLE = PieceSuggestion(**{name: Suggestion(reasons=["unreadable"]) for name in FIELDS})
