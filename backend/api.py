import json
import os
import shutil
import uuid
from contextlib import ExitStack
from datetime import datetime
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from typing import Any, List, Literal, Optional
from urllib.parse import quote
from uuid import UUID

import pymupdf as fitz
from fastapi import BackgroundTasks, Body, Depends, FastAPI, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

from api_jobs import (
    ExportJobRequest, PiecesExportRequest, background_export_task, confirm_reviewed_parts, delete_job_files, jobs_db,
    ReviewEdit, latest_job, load_jobs, load_results, outdated_inputs, pieces_export_task, reviewed_results, save_job_meta,
    store_review, write_job_json,
)
from core.export_package import (
    PackageRequest, WorkDetails, build_export_plan, check_templates, load_work_details, metadata_defaults,
    normalize_export_key, write_export_zip,
)
from core.part_options import PartOptions, load_part_options, save_part_options
from core.export_settings import ExportSettings, load_export_settings, save_export_settings
from core.mapping import add_instrument_term, load_mapping, save_mapping, standardize_name
from core.pdf_preparation import (
    Preparation, ReviewSource, StaleReview, crop_page, overlay_sheets, preparation_path,
)
from core.piece_checks import confirmed_names
from core.piece_details import (
    PieceEntry, confirm_piece, load_piece_details, piece_details_path, piece_source, save_piece_entry,
)
from core.piece_export import plan_pieces, plan_state
from core.piece_list import match_list, parse_list
from core.piece_recognition import (
    claim_recognition, is_recognized, piece_pdfs, recognition_running, recognize_pieces,
)
from core.piece_split import (
    BookDraft, BookSplit, analyze_book, book_draft_path, delete_book_drafts, load_book_draft,
)
from core.scan_cleanup import clean_page, is_bitonal
from core.project_files import pdf_filename, project_voice_lock, split_source_marker
from core.score_import import import_files, source_path
from core.title_search import search_pdf
from core.voice_assignments import (
    ConfirmedAssignment, delete_confirmed_assignment, load_confirmed_assignment, load_voice_record,
    normalize_assignment, update_confirmed_assignment,
)
from core.voice_drafts import VoiceReviewDraft, load_voice_draft, voice_draft_path

DATA_DIR = os.getenv("DATA_DIR", "../data")
OUTPUT_DIR = os.path.join(DATA_DIR, "exports")
UPLOAD_DIR = os.path.join(DATA_DIR, "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)
os.makedirs(OUTPUT_DIR, exist_ok=True)


load_jobs()


def validate_project_name(name: str) -> str:
    if not name.strip() or name in (".", "..") or any(c in name for c in "/\\\x00"):
        raise ValueError("A single project folder name is required")
    return name


async def check_project_path(request: Request):
    if "project_name" in request.path_params:
        try:
            validate_project_name(request.path_params["project_name"])
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc


app = FastAPI(title="muSheetFlow API", dependencies=[Depends(check_project_path)])
app.mount("/exports", StaticFiles(directory=OUTPUT_DIR), name="exports")

# "parts": one piece, split into its parts. "pieces": one part, a mix of books and individual pieces.
Workflow = Literal["parts", "pieces"]


class ProjectCreate(BaseModel):
    name: str
    workflow: Workflow = "parts"

    @field_validator("name")
    @classmethod
    def strip_name(cls, v: str) -> str:
        return validate_project_name(v.strip())


class ProjectSettings(WorkDetails):
    rotation: int = 0
    do_split: bool = False
    crop_x: float = 0
    crop_y: float = 0
    crop_w: float = 100
    crop_h: float = 100
    auto_deskew: bool = True
    auto_enhance: bool = True
    remove_white_pages: bool = False
    jpeg_quality: int = 75
    target_language: str = "Deutsch"
    tab: str = "upload"
    output_format: str = "Automatic"
    auto_tight_crop: bool = False
    clean_scans: bool = False
    workflow: Workflow = "parts"
    # Only for "pieces": the part of all PDFs without one of their own, and whether the ZIP gets new pages.
    part: ConfirmedAssignment = ConfirmedAssignment()
    process_pages: bool = False
    combined_pdf: bool = False
    # Number the PDFs in the ZIP in the order of the project, instead of the pages entered for them.
    number_pieces: bool = False
    page_scale: int = Field(default=100, ge=50, le=150)
    # The table of contents as entered by the user. It tells what to look for.
    piece_list: str = Field(default="", max_length=100_000)


# Older versions trimmed 5 % on every side unless told otherwise, which cut off titles and
# composers. Projects saved with exactly that default get the whole page back.
_FORMER_CROP = {"crop_x": 5, "crop_y": 5, "crop_w": 90, "crop_h": 90}
_FULL_PAGE = {"crop_x": 0, "crop_y": 0, "crop_w": 100, "crop_h": 100}


def _settings_path(project_name: str) -> str:
    return os.path.join(UPLOAD_DIR, project_name, "settings.json")


def _saved_settings(project_name: str) -> dict:
    try:
        with open(_settings_path(project_name)) as f:
            settings = json.load(f)
    except (OSError, ValueError):
        return {}
    return settings if isinstance(settings, dict) else {}


def _workflow(project_name: str) -> str:
    """Projects of older versions do not name a workflow and split a piece into its parts."""
    return "pieces" if _saved_settings(project_name).get("workflow") == "pieces" else "parts"


@app.get("/projects/{project_name}/settings")
async def get_project_settings(project_name: str):
    project_path = os.path.join(UPLOAD_DIR, project_name)
    if not os.path.exists(project_path):
        return Response(status_code=404)
    path = _settings_path(project_name)
    if os.path.exists(path):
        with open(path, "r") as f:
            settings = json.load(f)
        if all(settings.get(name) == value for name, value in _FORMER_CROP.items()):
            settings.update(_FULL_PAGE)
        if settings.get("output_format") == "As Cropped":  # Former spelling, which gave A4 pages.
            settings["output_format"] = "As cropped"
        return settings
    return ProjectSettings().model_dump()


@app.put("/projects/{project_name}/settings")
async def update_project_settings(project_name: str, settings: ProjectSettings):
    project_path = os.path.join(UPLOAD_DIR, project_name)
    if not os.path.exists(project_path):
        return Response(status_code=404)
    settings.workflow = _workflow(project_name)  # Chosen once, when the project is created.
    write_job_json(_settings_path(project_name), settings.model_dump())
    return settings.model_dump()


@app.post("/projects/")
async def create_project(project: ProjectCreate):
    project_path = os.path.join(UPLOAD_DIR, project.name)
    if os.path.isdir(project_path):
        if project.workflow != _workflow(project.name):
            raise HTTPException(409, "A project with this name already exists")
    else:
        # Older versions also let users keep jobs after deleting a project. Detach
        # those jobs before a new directory can give the same name a different meaning.
        for job_id, job in list(jobs_db.items()):
            if job.get("project") == project.name and not job.get("detached"):
                write_job_json(Path(OUTPUT_DIR) / job_id / "job_meta.json", {**job, "detached": True})
                job["detached"] = True
        os.makedirs(project_path, exist_ok=True)
        if project.workflow != "parts":
            write_job_json(_settings_path(project.name), ProjectSettings(workflow=project.workflow).model_dump())
    return {"status": "success", "project_name": project.name, "path": project_path}


@app.post("/projects/{project_name}/upload")
def upload_files(project_name: str, files: List[UploadFile] = File(...)):
    project_path = os.path.join(UPLOAD_DIR, project_name)
    if not os.path.exists(project_path):
        raise HTTPException(404, "Project not found")

    try:
        saved_files = import_files(Path(project_path), files)
    except BlockingIOError:
        raise HTTPException(409, "Wait for the current export or split to finish")
    except FileExistsError:
        raise HTTPException(409, "A file with this name already exists")
    except (ValueError, RuntimeError, OverflowError) as exc:
        raise HTTPException(400, "Invalid PDF or ZIP. Check the files, names and archive limits.") from exc

    return {"status": "success", "saved_files": saved_files}


@lru_cache(maxsize=4096)
def _page_count(path: Path, modified: int):
    try:
        with fitz.open(path) as document:
            return document.page_count
    except (RuntimeError, ValueError):
        return None


@app.get("/projects/{project_name}/files")
def list_files(project_name: str):
    project_path = os.path.join(UPLOAD_DIR, project_name)
    if not os.path.exists(project_path):
        raise HTTPException(404, "Project not found")

    files = []
    for f in os.listdir(project_path):
        if not pdf_filename(f):
            continue

        file_path = Path(project_path) / f
        try:
            stat = file_path.stat()
        except FileNotFoundError:
            continue  # A split running at the same time replaced this part.
        record = load_voice_record(project_path, f) or {}
        files.append(
            {
                "filename": f,
                # What the split review confirmed for this part; the export reads the same record.
                "assignment": normalize_assignment(record.get("assignment")),
                "source": record.get("source"),
                "source_pages": record.get("pages"),
                "page_count": _page_count(file_path, stat.st_mtime_ns),
                "split_source": split_source_marker(project_path, f).is_file(),
                "prepared": preparation_path(file_path).is_file(),
                "draft": voice_draft_path(file_path).is_file(),
                "size": stat.st_size,
                "created_at": datetime.fromtimestamp(stat.st_ctime).isoformat(),
            }
        )

    files.sort(key=lambda x: x["filename"])
    return files


def _project_pdf(project_name: str, filename: str) -> Path:
    path = Path(UPLOAD_DIR) / project_name / filename
    if not pdf_filename(filename) or not path.is_file():
        raise HTTPException(404, "PDF not found")
    return path


@app.get("/projects/{project_name}/files/{filename}/preparation")
def get_preparation(project_name: str, filename: str):
    path = _project_pdf(project_name, filename)
    with project_voice_lock(path.parent), fitz.open(path) as doc:
        source = ReviewSource.load(path)
        return {
            "page_count": len(doc), "revision": source.revision, "plan": source.plan,
            "sizes": [(page.rect.width, page.rect.height) for page in doc],
            "has_draft": load_voice_draft(path, source.revision) is not None,
            "book_drafts": [mode for mode, numbered in (("pieces", False), ("numbered", True))
                            if (draft := load_book_draft(path, source.revision, numbered)) and draft.edited],
        }


@app.get("/projects/{project_name}/files/{filename}/sheet-overlay")
def sheet_overlay(
    project_name: str, filename: str, rotation: int = Query(0, ge=0, le=270, multiple_of=90),
    without: list[int] = Query([]),
):
    """All original sheets on top of each other, except those with settings of their own."""
    with fitz.open(_project_pdf(project_name, filename)) as doc:
        image = overlay_sheets(doc, rotation, set(without))
    if image is None:
        raise HTTPException(404, "No sheets left")
    output = BytesIO()
    image.save(output, "JPEG", quality=85)
    return Response(output.getvalue(), media_type="image/jpeg", headers={"Cache-Control": "no-store"})


class PreparationRequest(BaseModel):
    revision: str
    plan: Preparation
    discard_draft: bool = False


@app.put("/projects/{project_name}/files/{filename}/preparation")
def save_preparation(project_name: str, filename: str, request: PreparationRequest):
    path = _project_pdf(project_name, filename)
    try:
        with project_voice_lock(path.parent, replacing=True), fitz.open(path) as doc:
            current = ReviewSource.load(path)
            if current.revision != request.revision:
                raise HTTPException(409, "The PDF or its preparation changed. Reopen the preparation.")
            try:
                layout = request.plan.layout(doc)
            except ValueError as exc:
                raise HTTPException(400, str(exc)) from exc
            updated = ReviewSource(current.digest, request.plan)
            if current.plan != updated.plan:
                if not request.discard_draft and load_voice_draft(path, current.revision) is not None:
                    raise HTTPException(409, "A review draft exists. Reopen the preparation before changing it.")
                if updated.plan == Preparation():
                    preparation_path(path).unlink(missing_ok=True)
                else:
                    write_job_json(preparation_path(path), {"digest": updated.digest, "plan": updated.plan.saved_form()})
                voice_draft_path(path).unlink(missing_ok=True)
                delete_book_drafts(path)
            return {"revision": updated.revision, "page_count": len(layout)}
    except BlockingIOError:
        raise HTTPException(409, "Wait for the current export or split to finish")


@app.put("/projects/{project_name}/files/{filename}/assignment")
def save_assignment(project_name: str, filename: str, assignment: ConfirmedAssignment):
    """Confirm the part of a single PDF. Without an instrument, processing suggests one again."""
    path = _project_pdf(project_name, filename)
    try:
        with project_voice_lock(path.parent, replacing=True):
            if split_source_marker(path.parent, filename).is_file():
                raise HTTPException(409, "This PDF is split. Assign its parts instead.")
            return {"assignment": update_confirmed_assignment(path.parent, filename, assignment)}
    except BlockingIOError:
        raise HTTPException(409, "Wait for the current export or split to finish")


class VoiceGroupIn(BaseModel):
    name: str
    pages: List[int]
    # Fields confirmed in the split dialog. Older clients send only a name.
    assignment: Optional[ConfirmedAssignment] = None


class SplitVoicesRequest(BaseModel):
    groups: List[VoiceGroupIn]
    source_revision: Optional[str] = None
    delete_original: bool = False  # Accepted for compatibility with existing clients.


@app.put("/projects/{project_name}/files/{filename}/voice-draft")
def save_voice_draft(project_name: str, filename: str, draft: VoiceReviewDraft):
    pdf_path = _project_pdf(project_name, filename)
    # Drafts may be saved during an export, but never across a change of layout.
    with project_voice_lock(pdf_path.parent):
        if draft.source_revision != ReviewSource.load(pdf_path).revision:
            raise HTTPException(409, "The PDF or its preparation changed. Reopen the voice review.")
        write_job_json(voice_draft_path(pdf_path), draft.model_dump(exclude_unset=True, by_alias=True))
    return {"status": "success"}


_voice_progress: dict[tuple[str, str, UUID], dict] = {}


@app.get("/projects/{project_name}/files/{filename}/voice-analysis-progress/{progress_id}")
async def voice_analysis_progress(project_name: str, filename: str, progress_id: UUID):
    return JSONResponse(
        _voice_progress.get((project_name, filename, progress_id)),
        headers={"Cache-Control": "no-store"},
    )


@app.post("/projects/{project_name}/files/{filename}/analyze-voices")
def analyze_voices(  # Sync, so the slow analysis runs in the thread pool, not the event loop.
    project_name: str,
    filename: str,
    target_language: str = "Deutsch",
    resume_draft: bool = False,
    progress_id: UUID | None = None,
    revision: str | None = None,
):
    from core.voice_split import analyze_pdf_voices

    pdf_path = _project_pdf(project_name, filename)
    source = ReviewSource.load(pdf_path)
    if revision and revision != source.revision:
        raise HTTPException(409, "The preparation changed. Reopen the voice review.")

    key = (project_name, filename, progress_id) if progress_id is not None else None

    def report(phase: str, done: int, total: int) -> None:
        if key is not None:
            _voice_progress[key] = {"phase": phase, "done": done, "total": total}

    try:
        report("open", 0, 0)
        revision = source.revision
        if resume_draft:
            draft = load_voice_draft(pdf_path, revision)
            if draft is not None:
                return {"draft": draft}
        options = {"report": report} if key is not None else {}
        if source.plan != Preparation():
            options["preparation"] = source.plan
        result = analyze_pdf_voices(str(pdf_path), target_language=target_language, **options)
        result["source_revision"] = revision
        return result
    except Exception as e:
        return Response(status_code=500, content=str(e))
    finally:
        if key is not None:
            _voice_progress.pop(key, None)


def _page_image(page, bounds):
    scale = 1800 / max(bounds.width, bounds.height)
    image = page.get_pixmap(matrix=fitz.Matrix(scale, scale), clip=bounds, alpha=False, annots=True)
    return Response(
        image.tobytes("jpeg", jpg_quality=92),
        media_type="image/jpeg",
        headers={"Cache-Control": "no-store"},
    )


@app.get("/projects/{project_name}/files/{filename}/voice-preview/{page_index}")
def voice_page_preview(
    project_name: str, filename: str, page_index: int, region: Literal["header", "page", "original"] = "header",
    revision: str | None = None, turn: int = Query(0, ge=-1, le=1),
    rotation: int = Query(0, ge=0, le=270, multiple_of=90), cleaned: bool = False,
):
    """Render a page; cleaned shows it without specks, as the export draws it. turn sets a sideways scan upright by quarter turns counterclockwise.
    rotation previews a clockwise turn of the original that is not saved yet."""
    path = _project_pdf(project_name, filename)
    with fitz.open(path) as document:
        source = ReviewSource.load(path)
        if revision and revision != source.revision:
            raise HTTPException(409, "The preparation changed. Reopen the voice review.")
        plan = Preparation() if region == "original" else source.plan
        layout = plan.layout(document)
        if not 0 <= page_index < len(layout):
            raise HTTPException(404, "Page not found")
        index, box = layout[page_index]
        page = document[index]
        crop_page(page, box)
        if turn or rotation:
            page.set_rotation((page.rotation - 90 * turn + rotation) % 360)
        bounds = page.rect
        if region == "header":
            bounds.y1 = bounds.y0 + bounds.height * 0.22
        elif cleaned and is_bitonal(page):
            scale = 1800 / max(bounds.width, bounds.height)
            output = BytesIO()
            clean_page(page, (round(bounds.width * scale), round(bounds.height * scale)))[0].save(output, "JPEG", quality=92)
            return Response(output.getvalue(), media_type="image/jpeg", headers={"Cache-Control": "no-store"})
        return _page_image(page, bounds)


@app.post("/projects/{project_name}/files/{filename}/split-voices")
async def split_voices(
    project_name: str,
    filename: str,
    req: SplitVoicesRequest,
):
    from core.voice_split_revisions import replace_voice_split

    if req.delete_original:
        raise HTTPException(400, "Splitting retains the original PDF")
    if not pdf_filename(filename):
        raise HTTPException(400, "A PDF filename is required")
    project_path = os.path.join(UPLOAD_DIR, project_name)
    pdf_path = os.path.join(project_path, filename)
    if not os.path.exists(pdf_path):
        return Response(status_code=404)

    try:
        groups_payload = [g.model_dump() for g in req.groups]
        created = replace_voice_split(project_path, filename, groups_payload, source_revision=req.source_revision)
        return {"status": "success", "created_files": created}
    except BlockingIOError:
        return Response(status_code=409, content="Wait for the current export or split before replacing the voices.")
    except StaleReview:
        raise HTTPException(409, "The PDF or its preparation changed. Reopen the voice review.")
    except ValueError as e:
        return Response(status_code=400, content=str(e))
    except Exception as e:
        return Response(status_code=500, content=str(e))


@app.delete("/projects/{project_name}/files")
async def delete_files(project_name: str, files: List[str] = Body(...)):
    project_path = os.path.join(UPLOAD_DIR, project_name)
    if not os.path.exists(project_path):
        raise HTTPException(404, "Project not found")

    if not all(pdf_filename(file) for file in files):
        raise HTTPException(400, "Only project PDF filenames can be deleted")
    deleted_files = []
    try:
        # A running export reads these PDFs, and a split may be replacing them.
        with project_voice_lock(project_path, replacing=True):
            for file in files:
                file_path = os.path.join(project_path, file)
                if os.path.exists(file_path):
                    os.remove(file_path)
                    split_source_marker(project_path, file).unlink(missing_ok=True)
                    delete_confirmed_assignment(project_path, file)
                    source_path(project_path, file).unlink(missing_ok=True)
                    voice_draft_path(Path(file_path)).unlink(missing_ok=True)
                    delete_book_drafts(Path(file_path))
                    preparation_path(Path(file_path)).unlink(missing_ok=True)
                    piece_details_path(file_path).unlink(missing_ok=True)
                    deleted_files.append(file)
    except BlockingIOError:
        raise HTTPException(409, "Wait for the current export or split to finish")

    return {"status": "success", "deleted_files": deleted_files}


# --- PIECES API: original books stay in the project, only their pieces go into the ZIP ---

def _pieces_project(project_name: str) -> Path:
    path = Path(UPLOAD_DIR) / project_name
    if not path.is_dir():
        raise HTTPException(404, "Project not found")
    if _workflow(project_name) != "pieces":
        raise HTTPException(409, "This project splits one piece into its parts")
    return path


@app.post("/projects/{project_name}/files/{filename}/analyze-book")
def analyze_piece_book(project_name: str, filename: str, progress_id: UUID | None = None, numbered: bool = False,
                       fresh: bool = False):
    """The boundaries as last left, otherwise as recognized. fresh starts again from the recognition."""
    _pieces_project(project_name)
    path = _project_pdf(project_name, filename)
    key = (project_name, filename, progress_id)

    def report(done, total):
        if progress_id:
            _voice_progress[key] = {"phase": "book", "done": done, "total": total}

    try:
        titles = [] if numbered else [entry["title"] for entry in parse_list(_saved_settings(project_name).get("piece_list", ""))]
        source = ReviewSource.load(path)
        book = analyze_book(path, source, report, numbered=numbered, titles=titles, fresh=fresh)
        with project_voice_lock(path.parent):
            # Changed in another window meanwhile: that draft counts, not this reading.
            draft = load_book_draft(path, source.revision, numbered)
            if path.is_file() and ReviewSource.load(path).revision == source.revision and (fresh or not draft or not draft.edited):
                write_job_json(book_draft_path(path, numbered), BookDraft(book=book, titles=titles).model_dump())
        return book
    finally:
        _voice_progress.pop(key, None)


@app.put("/projects/{project_name}/files/{filename}/book-draft")
def save_book_draft(project_name: str, filename: str, book: BookSplit):
    _pieces_project(project_name)
    path = _project_pdf(project_name, filename)
    with project_voice_lock(path.parent):
        if book.revision != ReviewSource.load(path).revision:
            raise HTTPException(409, "The book or preparation changed. Check the boundaries again.")
        write_job_json(book_draft_path(path, book.numbers is not None), BookDraft(book=book, edited=True).model_dump())
    return {"status": "success"}


@app.post("/projects/{project_name}/files/{filename}/split-book")
def split_piece_book(project_name: str, filename: str, book: BookSplit):
    from core.voice_split_revisions import replace_voice_split

    project = _pieces_project(project_name)
    _project_pdf(project_name, filename)
    try:
        groups = book.groups(load_confirmed_assignment(project, filename))
        created = replace_voice_split(project, filename, groups, source_revision=book.revision, book=book)
        return {"created_files": created}
    except BlockingIOError:
        raise HTTPException(409, "Wait for the current export or split to finish")
    except StaleReview:
        raise HTTPException(409, "The book or preparation changed. Check the boundaries again.")
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


def _plan_project_pieces(project: Path):
    settings = _saved_settings(project.name)
    common = normalize_assignment(settings.get("part"))
    pieces = []
    for path in piece_pdfs(project):
        details = load_piece_details(path)
        part = load_confirmed_assignment(project, path.name) or common or {}
        pieces.append({
            "source": path.name, "revision": piece_source(path).revision,
            **({"prefix": details.prefix} if details.prefix else {}),
            **({"number": details.entered.number} if details.entered.number else {}),
            # Pages with several pieces need no title of their own.
            **({"label": f"{project.name} Seite {details.number}"}
               if details.entered.number and details.entered.title == "" else {}),
            "instrument": part.get("instrument", ""), "voice": part.get("voice", ""),
            **{name: details.value(name) for name in ("title", "composer", "arranger")},
        })
    return plan_pieces(pieces, in_order=settings.get("number_pieces") is True)


@app.get("/projects/{project_name}/pieces")
def list_pieces(project_name: str):
    """Details of every piece for the review, its name in the ZIP, and whether they are still being read."""
    project = _pieces_project(project_name)
    with project_voice_lock(project):
        return _piece_review(project)


def _piece_review(project):
    running = recognition_running(project)  # Before the pieces, so that the last result is not missed.
    entries = _plan_project_pieces(project)
    names = confirmed_names(UPLOAD_DIR)
    pieces = []
    for entry in entries:
        path = project / entry["source"]
        pieces.append({
            "filename": path.name, "recognized": is_recognized(path), "export_name": entry["path"],
            "revision": entry["revision"], "page_count": _page_count(path, path.stat().st_mtime_ns),
            "assignment": load_confirmed_assignment(project, path.name), **load_piece_details(path).fields(path.name, names),
        })
    return {"running": running, "state": plan_state(entries), "names": names, "pieces": pieces}


@app.post("/projects/{project_name}/pieces/recognition")
def start_piece_recognition(project_name: str, background_tasks: BackgroundTasks):
    """Read the pieces that are new or prepared differently. What the user entered stays."""
    project = _pieces_project(project_name)
    if claim_recognition(project):
        background_tasks.add_task(recognize_pieces, project)
    return {"status": "success"}


@app.put("/projects/{project_name}/files/{filename}/piece")
def save_piece(project_name: str, filename: str, entry: PieceEntry):
    _pieces_project(project_name)
    path = _project_pdf(project_name, filename)
    with project_voice_lock(path.parent):
        return save_piece_entry(path, entry).fields(filename, confirmed_names(UPLOAD_DIR))


@app.post("/projects/{project_name}/files/{filename}/piece/confirmation")
def confirm_piece_details(project_name: str, filename: str):
    _pieces_project(project_name)
    path = _project_pdf(project_name, filename)
    with project_voice_lock(path.parent):
        return confirm_piece(path).fields(filename, confirmed_names(UPLOAD_DIR))


class PieceListText(BaseModel):
    text: str = Field(max_length=100_000)


@app.post("/projects/{project_name}/pieces/list")
def compare_piece_list(project_name: str, request: PieceListText):
    """Which piece each entry of a table of contents belongs to, what is missing and what is not listed."""
    project = _pieces_project(project_name)
    pieces = []
    with project_voice_lock(project):
        for path in piece_pdfs(project):
            title = load_piece_details(path).fields(path.name, ())["title"]
            names = [title["value"], title["alternative"], path.stem]
            pieces.append({"filename": path.name, "names": list(dict.fromkeys(filter(None, names)))})
    entries, unlisted = match_list(parse_list(request.text), pieces)
    return {"entries": entries, "unlisted": unlisted}


class TitleSearch(BaseModel):
    titles: list[str] = Field(max_length=1000)


@app.post("/projects/{project_name}/files/{filename}/find-titles")
def find_titles_in_file(project_name: str, filename: str, request: TitleSearch):
    """The pages of one PDF on which titles of the list stand, for those that no piece is named after."""
    _pieces_project(project_name)
    path = _project_pdf(project_name, filename)
    found = search_pdf(path, ReviewSource.load(path).plan, request.titles)
    return [{"title": request.titles[index], "pages": pages} for index, pages in sorted(found.items())]


@app.post("/projects/{project_name}/pieces/list-text")
def read_piece_list(project_name: str, file: UploadFile = File(...)):
    """The text of a table of contents. The file is only read, not kept."""
    _pieces_project(project_name)
    content = file.file.read(20 * 1024 * 1024 + 1)
    if len(content) > 20 * 1024 * 1024:
        raise HTTPException(413, "The list is too large")
    if content.startswith(b"%PDF"):
        try:
            with fitz.open(stream=content, filetype="pdf") as pdf:
                text = "\n".join(page.get_text() for page in pdf)
        except (RuntimeError, ValueError) as exc:
            raise HTTPException(400, "Invalid PDF") from exc
    else:
        try:
            text = content.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = content.decode("cp1252", errors="replace")
    if not text.strip() or "\x00" in text:
        raise HTTPException(422, "No text found. Type the list or paste it.")
    return {"text": "\n".join(line.strip() for line in text.splitlines() if line.strip())[:100_000]}


@app.put("/projects/{project_name}/pieces")
def save_pieces(project_name: str, entries: dict[str, PieceEntry]):
    """Save the entries of several pieces at once, by file name."""
    project = _pieces_project(project_name)
    paths = {name: _project_pdf(project_name, name) for name in entries}
    with project_voice_lock(project):
        for name, entry in entries.items():
            save_piece_entry(paths[name], entry)
    return {"status": "success"}


@app.post("/projects/{project_name}/pieces/export")
def start_pieces_export(project_name: str, req: PiecesExportRequest, background_tasks: BackgroundTasks):
    project = _pieces_project(project_name)
    running = latest_job(project_name)
    if running and running["status"] in {"pending", "processing"}:
        return {"job_id": running["id"]}
    with project_voice_lock(project):
        entries = _plan_project_pieces(project)
    if not entries:
        raise HTTPException(422, "Add at least one PDF")
    job_id = _new_job(project_name, req, workflow="pieces")
    background_tasks.add_task(pieces_export_task, job_id, project, req, entries)
    return {"job_id": job_id}


# --- JOBS API ---

def _new_job(project_name: str, req: ExportJobRequest, **details) -> str:
    job_id = str(uuid.uuid4())
    jobs_db[job_id] = {
        "id": job_id,
        "project": project_name,
        "created_at": datetime.now().astimezone().isoformat(timespec="milliseconds"),
        "status": "pending",
        "progress": 0,
        "total": 0,
        "target_language": req.target_language,
        "automatic": req.automatic,
        "page_settings": req.page_settings(),
        **details,
    }
    save_job_meta(job_id)
    return job_id


@app.post("/projects/{project_name}/export")
async def start_export(
    project_name: str, req: ExportJobRequest, background_tasks: BackgroundTasks
):
    if not os.path.isdir(os.path.join(UPLOAD_DIR, project_name)):
        raise HTTPException(404, "Project not found")
    if _workflow(project_name) != "parts":
        raise HTTPException(409, "This project exports multiple pieces")
    if req.automatic:  # Two open windows must not start the same work twice.
        running = latest_job(project_name)
        if running and running["status"] in {"pending", "processing"}:
            return {"job_id": running["id"]}
    job_id = _new_job(project_name, req)
    background_tasks.add_task(background_export_task, job_id, project_name, req)
    return {"job_id": job_id}


@app.get("/projects/{project_name}/processing")
def project_processing(project_name: str):
    """The newest job of a project and the PDFs that changed since it read them."""
    project_path = os.path.join(UPLOAD_DIR, project_name)
    if not os.path.isdir(project_path):
        raise HTTPException(404, "Project not found")
    job = latest_job(project_name)
    if job and job.get("workflow", "parts") != _workflow(project_name):
        job = None  # A project recreated before this version could still have jobs in the other mode.
    ready = job and job["status"] in {"awaiting_assignment", "completed"}
    return {"job": job, "outdated_files": outdated_inputs(job, project_path) if ready else []}


@app.get("/jobs")
async def list_jobs():
    return list(jobs_db.values())


@app.get("/jobs/{job_id}")
async def get_job_status(job_id: str):
    if job_id not in jobs_db:
        return Response(status_code=404)
    return jobs_db[job_id]


@app.get("/jobs/{job_id}/download")
def download_job(job_id: str, previous: bool = False):
    job = jobs_db.get(job_id)
    if job and job.get("zip_outdated") and not previous:
        raise HTTPException(409, "Parts changed after export. Create a new ZIP.")
    path = os.path.join(OUTPUT_DIR, job["result_file"]) if job and job.get("result_file") else ""
    if not os.path.isfile(path):
        raise HTTPException(404, "ZIP not found")
    suffix = " - previous" if job.get("zip_outdated") else ""
    return FileResponse(path, media_type="application/zip", filename=f"{job['project']}{suffix}.zip",
                        headers={"Cache-Control": "no-store"})


@app.get("/jobs/{job_id}/files/{filename}/pages/{page_index}")
def job_page_preview(job_id: str, filename: str, page_index: int):
    """Render a page of a processed part as it goes into the ZIP."""
    if job_id not in jobs_db or not pdf_filename(filename):
        raise HTTPException(404, "File not found")
    path = Path(OUTPUT_DIR) / job_id / filename
    if not path.is_file():
        raise HTTPException(404, "File not found")
    with fitz.open(path) as document:
        if not 0 <= page_index < len(document):
            raise HTTPException(404, "Page not found")
        page = document[page_index]
        return _page_image(page, page.rect)


@app.get("/jobs/{job_id}/download_single")
def download_single_job_file(job_id: str, temp_file: str, instrument: str, key: str = ""):
    if job_id not in jobs_db:
        return Response(status_code=404)

    job_dir = os.path.join(OUTPUT_DIR, job_id)
    project_name = jobs_db[job_id]["project"]

    if not pdf_filename(temp_file):
        raise HTTPException(400, "A PDF filename is required")
    src_pdf = os.path.join(job_dir, temp_file)
    if not os.path.exists(src_pdf):
        return Response(status_code=404)

    _ALLOWED_PUNCT = set(" -_.,()'+♭♯")
    label = " ".join(filter(None, (instrument.strip(), normalize_export_key(key))))
    safe_instrument = "".join(
        c for c in label if c.isalpha() or c.isdigit() or c in _ALLOWED_PUNCT
    ).strip()
    if not safe_instrument:
        safe_instrument = "Unknown"

    pdf_doc = fitz.open(src_pdf)
    metadata = pdf_doc.metadata
    
    metadata["title"] = metadata.get("title") or project_name
    metadata["subject"] = safe_instrument
    metadata["keywords"] = safe_instrument
    
    pdf_doc.set_metadata(metadata)
    out_bytes = pdf_doc.tobytes()
    pdf_doc.close()

    target_filename = f"{project_name} - {safe_instrument}.pdf"
    encoded_filename = quote(target_filename)
    
    return Response(
        content=out_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{encoded_filename}"}
    )


# -- EXPORT SETTINGS API --

@app.get("/export-settings")
async def get_export_settings():
    # null until settings are saved: the dialog then uses its defaults.
    return load_export_settings()


@app.put("/export-settings")
async def update_export_settings(settings: ExportSettings):
    try:
        check_templates(settings.filename_template, settings.folder_template)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    save_export_settings(settings)
    return settings


# -- MAPPING API --

@app.get("/mapping")
async def get_mapping():
    return load_mapping()


@app.post("/mapping")
async def update_mapping(mapping: list[Any]):
    save_mapping(mapping)
    return {"status": "success"}


class InstrumentTerm(BaseModel):
    term: str
    instrument: str
    language: Literal["Deutsch", "English"]


@app.post("/mapping/terms")
async def remember_term(rule: InstrumentTerm):
    try:
        add_instrument_term(rule.term, rule.instrument, rule.language)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return {"status": "success"}


# -- PART OPTIONS API --

@app.get("/part-options")
async def get_part_options():
    return load_part_options()


@app.put("/part-options")
async def update_part_options(options: PartOptions):
    save_part_options(options)
    return options


@app.delete("/projects/{project_name}")
def delete_project(project_name: str, delete_jobs: bool = False):
    """Delete a project. Its jobs and their ZIPs stay unless delete_jobs is set."""
    project_path = os.path.join(UPLOAD_DIR, project_name)
    if not os.path.isdir(project_path) and os.path.isdir(UPLOAD_DIR):
        # Fallback for legacy projects created with leading/trailing whitespace
        for d in os.listdir(UPLOAD_DIR):
            if d.strip() == project_name.strip() and os.path.isdir(os.path.join(UPLOAD_DIR, d)):
                project_path = os.path.join(UPLOAD_DIR, d)
                break
    if os.path.isdir(project_path):
        jobs = [job for job in list(jobs_db.values())
                if not job.get("detached") and job["project"].strip() == project_name.strip()]
        if any(job["status"] in {"processing", "pending"} for job in jobs):
            raise HTTPException(409, "Wait for the project's job to finish before deleting it")
        try:
            with ExitStack() as locks:
                locks.enter_context(project_voice_lock(project_path, replacing=True))
                # Take every lock before removing the first file. A ZIP can still need its original.
                for job in jobs:
                    folder = Path(OUTPUT_DIR) / job["id"]
                    if folder.is_dir():
                        locks.enter_context(project_voice_lock(folder, replacing=True))
                shutil.rmtree(project_path)
                if delete_jobs:
                    for job in jobs:
                        delete_job_files(job, OUTPUT_DIR)
                        jobs_db.pop(job["id"], None)
        except BlockingIOError as exc:
            raise HTTPException(409, "Wait for the current edit, export or split to finish") from exc
        return {"status": "success", "message": f"Project {project_name} deleted"}
    return Response(status_code=404)


@lru_cache(maxsize=256)
def _draft_counts(pdf: Path, version: tuple):
    """Cache two counts only, never the draft's embedded thumbnails."""
    draft = load_voice_draft(pdf, ReviewSource.load(pdf).revision)
    if not draft:
        return None
    included = [g for g in draft["groups"] if not g.get("excluded")
                and any(not page.get("skipped") for page in g["pages"])]
    # Same review criteria as isOpenForReview, regardless of which copies are expanded.
    pending = sum(1 for g in included if not normalize_assignment(g["assignment"])
                  or (not g.get("reviewed") and (g.get("review") or g.get("reviewReasons"))))
    return len(included), pending


def _project_review(directory: Path, files: list[str]):
    """Summarise active drafts and link to an unfinished one first."""
    drafts = []
    for name in sorted(files):
        pdf = directory / name
        draft = voice_draft_path(pdf)
        if not draft.is_file():
            continue
        try:
            prep = preparation_path(pdf)
            version = (pdf.stat().st_ctime_ns, draft.stat().st_ctime_ns, prep.stat().st_ctime_ns if prep.exists() else None)
            counts = _draft_counts(pdf, version)
        except (OSError, ValueError, KeyError, TypeError):
            continue  # Concurrent edits or a damaged preparation must not hide other projects.
        if counts:
            drafts.append((name, *counts))
    if not drafts:
        return None
    return {
        "filename": next((name for name, _, pending in drafts if pending), drafts[0][0]),
        "parts": sum(total for _, total, _ in drafts),
        "open": sum(pending for _, _, pending in drafts),
    }


@app.get("/projects")
def list_projects():
    if not os.path.exists(UPLOAD_DIR):
        return []

    projects = []
    for d in os.listdir(UPLOAD_DIR):
        d_path = os.path.join(UPLOAD_DIR, d)
        if os.path.isdir(d_path):
            files = [f for f in os.listdir(d_path) if pdf_filename(f)]
            workflow = _workflow(d)
            item = {"name": d, "file_count": len(files), "workflow": workflow}
            if workflow == "parts":
                item["review"] = _project_review(Path(d_path), files)
                sources = sum(split_source_marker(d_path, f).is_file() for f in files)
                if sources:
                    item["part_count"] = len(files) - sources
            projects.append(item)
    projects.sort(key=lambda x: x["name"])
    return projects


def _editing_job(job_id: str):
    """Keep saving a review, remapping its language and writing its ZIP mutually exclusive."""
    if job_id not in jobs_db:
        raise HTTPException(404, "Job not found")
    try:
        with project_voice_lock(Path(OUTPUT_DIR) / job_id, replacing=True):
            yield
    except BlockingIOError as exc:
        raise HTTPException(409, "Another edit or export is still in progress") from exc
    except FileNotFoundError as exc:
        raise HTTPException(404, "Job files unavailable") from exc


@app.post("/jobs/{job_id}/language", dependencies=[Depends(_editing_job, scope="function")])
def update_job_language(job_id: str, payload: dict = Body(...)):
    lang = payload.get("language", "Deutsch")
    job = jobs_db[job_id]
    results = load_results(job)
    if results:
        for row in results:
            if row.get("raw_ocr") and row.get("assignment_source", "ocr") == "ocr" and not row.get("reviewed"):
                info = standardize_name(row["raw_ocr"], target_language=lang)
                row.update({field: info[field] for field in ("instrument", "voice", "key")})
        store_review(job, results)
    job["target_language"] = lang
    save_job_meta(job_id)
    return {"status": "success", "language": lang}


@app.post("/jobs/{job_id}/results", dependencies=[Depends(_editing_job, scope="function")])
def save_job_results(job_id: str, payload: List[ReviewEdit] = Body(...)):
    if job_id not in jobs_db:
        return Response(status_code=404)
    job = jobs_db[job_id]
    try:
        results = reviewed_results(job, payload)
    except ValueError as exc:
        raise HTTPException(409, f"{exc}. Reopen the review.") from exc
    try:
        confirm_reviewed_parts(job, results, os.path.join(UPLOAD_DIR, job["project"]))
    except BlockingIOError:
        raise HTTPException(409, "Wait for the current export or split to finish")
    store_review(job, results)
    return {"status": "success"}


@app.get("/jobs/{job_id}/results")
async def get_job_results(job_id: str):
    if job_id not in jobs_db:
        return Response(status_code=404)

    res_path = os.path.join(OUTPUT_DIR, job_id, "results.json")
    if os.path.exists(res_path):
        with open(res_path, "r") as f:
            return json.load(f)
    return []


def _job_package_paths(job_id):
    if job_id not in jobs_db:
        raise HTTPException(404, "Job not found")
    job = jobs_db[job_id]
    project_dir = None if job.get("detached") else Path(UPLOAD_DIR) / job["project"]
    return job, Path(OUTPUT_DIR) / job_id, project_dir


@app.get("/jobs/{job_id}/export-defaults")
def job_export_defaults(job_id: str):
    job, job_dir, project_dir = _job_package_paths(job_id)
    filenames = sorted(path.name for path in job_dir.iterdir()
                       if pdf_filename(path.name) and path.is_file()) if job_dir.is_dir() else []
    metadata, conflicts = metadata_defaults(job["project"], job_dir, project_dir, filenames)
    originals = sorted(
        ({"filename": path.name, "split_source": split_source_marker(project_dir, path.name).is_file()}
         for path in project_dir.iterdir() if pdf_filename(path.name) and path.is_file()),
        key=lambda file: (not file["split_source"], file["filename"]),
    ) if project_dir and project_dir.is_dir() else []
    return {"metadata": metadata, "archive_id": load_work_details(project_dir).archive_id,
            "metadata_conflicts": conflicts, "originals": originals,
            "outdated_files": outdated_inputs(job, project_dir) if project_dir else []}


def _plan_job_package(job_id, request):
    job, job_dir, project_dir = _job_package_paths(job_id)
    try:
        preview = build_export_plan(job["project"], job_dir, project_dir, request)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return job, job_dir, project_dir, preview


@app.post("/jobs/{job_id}/export-preview")
def preview_job_export(job_id: str, request: PackageRequest):
    _, _, project_dir, preview = _plan_job_package(job_id, request)
    original = preview["manifest"]["original"]
    if original:
        path = project_dir / original["source"]
        try:
            preview["original_pages"] = _page_count(path, path.stat().st_mtime_ns)
        except OSError as exc:
            raise HTTPException(409, "Original file changed during preview") from exc
    return preview


@app.post("/jobs/{job_id}/finalize", dependencies=[Depends(_editing_job, scope="function")])
def finalize_job(job_id: str, request: PackageRequest):
    job, job_dir, project_dir, preview = _plan_job_package(job_id, request)
    # The historical API accepted assignment strings without a preview.
    legacy = request.options == PackageRequest(assignments={}).options and all(
        isinstance(assignment, str) for assignment in request.assignments.values()
    )
    if (request.preview_id is not None or not legacy) and request.preview_id != preview["preview_id"]:
        raise HTTPException(409, "Preview the current export paths before finalizing")

    if not legacy and preview["metadata_conflicts"]:
        raise HTTPException(422, "Confirm conflicting embedded metadata before finalizing")

    zip_name = f"export-{job_id}.zip"
    try:
        write_export_zip(Path(OUTPUT_DIR) / zip_name, job_dir, project_dir, preview["manifest"])
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    job["status"] = "completed"
    job["result_file"] = zip_name
    job.pop("zip_outdated", None)
    save_job_meta(job_id)
    return {"status": "success", "file": zip_name, "detached": bool(job.get("detached"))}


@app.delete("/jobs/{job_id}", dependencies=[Depends(_editing_job, scope="function")])
def delete_job(job_id: str):
    job = jobs_db.get(job_id)
    if job is None:
        raise HTTPException(404, "Job not found")
    if job["status"] in {"processing", "pending"}:
        raise HTTPException(409, "Wait for the job to finish before deleting it")
    delete_job_files(job, OUTPUT_DIR)
    del jobs_db[job_id]
    return {"status": "success"}
