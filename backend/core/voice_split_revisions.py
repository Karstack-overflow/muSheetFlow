"""Replace the active voices of one original while keeping the previous files."""
import os
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory, mkdtemp

from core.pdf_preparation import Preparation, ReviewSource, StaleReview, preparation_path
from core.piece_details import PieceEntry, load_piece_details, number_book_page, piece_details_path, save_piece_entry
from core.piece_split import delete_book_drafts
from core.voice_drafts import voice_draft_path
from core.project_files import mark_split_source, pdf_filename, project_voice_lock, split_source_marker
from core.voice_assignments import load_voice_record, voice_assignment_path
from core.voice_split import split_pdf_by_groups


def _previous_voices(project_path, source, revision):
    # A record with the digest of this source belongs to it, even when the source was
    # deleted and uploaded again. Legacy records lack the digest; for them the split
    # marker, which deleting the source clears, must still show the same source.
    marked = split_source_marker(project_path, source).is_file()
    sidecar_dir = voice_assignment_path(project_path, source).parent
    for sidecar in sorted(sidecar_dir.glob("*.json")):
        filename = sidecar.stem
        if not pdf_filename(filename) or filename == source:
            continue
        record = load_voice_record(project_path, filename, source=source)
        if record and (record.get("source_revision") == revision
                       or (marked and record.get("source_revision") is None)):
            if split_source_marker(project_path, filename).is_file():
                raise ValueError(f"{filename} is itself a split source. Resolve its derived voices first.")
            yield filename


def _same_piece(project, staging, name):
    previous = load_voice_record(project, name)
    current = load_voice_record(staging, name)
    return previous and current and all(previous.get(field) == current.get(field)
                                       for field in ("sha256", "source_regions", "pages"))


def replace_voice_split(project_path, source, groups, *, source_revision=None, book=None):
    project = Path(project_path)
    with project_voice_lock(project, replacing=True), TemporaryDirectory(dir=project) as directory:
        staging = Path(directory)
        review = ReviewSource.load(project / source)
        prepared = review.plan != Preparation()
        if (prepared or source_revision is not None) and source_revision != review.revision:
            raise StaleReview()
        # Archive the previous split of this original even after changing the cut.
        revision = review.digest
        previous = list(_previous_voices(project, source, revision))
        reserved = {path.name for path in project.iterdir()} - set(previous)
        created = split_pdf_by_groups(
            str(project / source), groups, directory, source, source_revision=revision, reserved_filenames=reserved,
            preparation=review.plan if prepared else None, book=book,
        )
        if not created:
            return created

        # Do not discard a checked title or assignment when another page changes.
        unchanged = set()
        if book:
            unchanged = {name for name in set(previous).intersection(created)
                         if _same_piece(project, staging, name)}
            previous = [name for name in previous if name not in unchanged]

        numbered = book and book.numbers is not None
        if numbered:
            width = max(2, len(str(max(book.numbers))))
            for name, number in zip(created, book.numbers, strict=True):
                prior = load_piece_details(project / name) if name in unchanged else None
                number_book_page(staging / name, number, width, prior)
        elif book:
            for name, number in zip(created, book.piece_numbers(), strict=True):
                if number and name not in unchanged:
                    save_piece_entry(staging / name, PieceEntry(number=number))

        archived = []
        published = []
        archive = None
        try:
            if previous:
                parent = project / ".previous-voice-splits" / source
                parent.mkdir(parents=True, exist_ok=True)
                archive = Path(mkdtemp(prefix="split-", dir=parent))
                voice_assignment_path(archive, source).parent.mkdir()
                for filename in previous:
                    pdf = project / filename
                    originals = [pdf, voice_assignment_path(project, filename)]
                    if book:
                        originals.extend(p for p in (piece_details_path(pdf), preparation_path(pdf)) if p.is_file())
                    for original in originals:
                        target = archive / original.relative_to(project)
                        target.parent.mkdir(exist_ok=True)
                        original.rename(target)
                        archived.append((target, original))

            voice_assignment_path(project, source).parent.mkdir(exist_ok=True)
            for filename in created:
                if piece_details_path(staging / filename).is_file():
                    target = piece_details_path(project / filename)
                    target.parent.mkdir(exist_ok=True)
                    if target.exists():
                        backup = staging / (filename + ".previous.json")
                        target.rename(backup)
                        archived.append((backup, target))
                    os.link(piece_details_path(staging / filename), target)
                    published.append(target)
                if filename in unchanged:
                    continue
                for target in (project / filename, voice_assignment_path(project, filename)):
                    os.link(staging / target.relative_to(project), target)
                    published.append(target)
            if book:
                # The marker doubles as the last accepted layout. Publish it last so
                # a failed replacement leaves the previous review intact.
                marker = split_source_marker(project, source)
                marker.parent.mkdir(exist_ok=True)
                saved = staging / "book.json"
                saved.write_text(book.model_dump_json(), encoding="utf-8")
                saved.replace(marker)
            else:
                mark_split_source(project, source)
        except OSError:
            for target in reversed(published):
                target.unlink()
            for moved, original in reversed(archived):
                moved.rename(original)
            if archive:
                shutil.rmtree(archive, ignore_errors=True)
            raise
        voice_draft_path(project / source).unlink(missing_ok=True)
        delete_book_drafts(project / source)
        return created
