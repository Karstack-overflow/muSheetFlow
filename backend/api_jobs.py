import io
import json
import os
import shutil
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory

import pymupdf as fitz
from pydantic import BaseModel, Field, StrictBool

from core import processor
from core.project_files import pdf_filename, project_voice_lock, split_source_marker
from core.pdf_preparation import ReviewSource
from core.piece_export import plan_state, prepared_pdf, write_pieces_zip
from core.voice_assignments import (
    ASSIGNMENT_FIELDS, ConfirmedAssignment, load_confirmed_assignment, load_voice_record, normalize_assignment,
    update_confirmed_assignment,
)
from core.score_import import read_source, suggest_part

class ExportJobRequest(BaseModel):
    rotation: int = 0
    do_split: bool = False
    crop: dict # x, y, width, height
    target_language: str = "Deutsch"
    auto_deskew: bool = True
    auto_enhance: bool = True
    remove_white_pages: bool = False
    auto_tight_crop: bool = False
    clean_scans: bool = False
    jpeg_quality: int = 70
    output_format: str = "A4 Portrait"
    page_scale: int = Field(default=100, ge=50, le=150)  # Percent of the size that fills the page.
    # Started by the project itself. A newer run replaces it unless a ZIP was made from it.
    automatic: bool = False

    def page_settings(self):
        """Everything that decides how the finished pages look."""
        # Left out unless used, so that pages of older versions count as unchanged.
        unused = {name for name, default in (("clean_scans", False), ("page_scale", 100)) if getattr(self, name) == default}
        return self.model_dump(exclude={"automatic", "target_language"} | unused) | {"rendering": _RENDERING}


class PiecesExportRequest(ExportJobRequest):
    # Draw the pages again as the settings say. Otherwise they stay as uploaded and prepared.
    process_pages: bool = False
    # One more PDF in the ZIP with all pieces and a bookmark for each.
    combined_pdf: bool = False

# Raise when the processing draws pages differently, so that older pages are not reused.
_RENDERING = 3

jobs_db = {}
DATA_DIR = os.getenv("DATA_DIR", "../data")
OUTPUT_DIR = os.path.join(DATA_DIR, "exports")
UPLOAD_DIR = os.path.join(DATA_DIR, "uploads")
os.makedirs(OUTPUT_DIR, exist_ok=True)

# Each worker holds a few 300 dpi pages, so more cores do not mean ever more workers.
_MAX_WORKERS = processor.OCR_WORKERS


def write_job_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=path.parent) as directory:
        staged = Path(directory) / path.name
        with staged.open("w", encoding="utf-8") as file:
            json.dump(value, file, ensure_ascii=False, indent=2)
        os.replace(staged, path)


def save_job_meta(job_id):
    write_job_json(Path(OUTPUT_DIR) / job_id / "job_meta.json", jobs_db[job_id].copy())


def load_jobs():
    """Read the saved jobs at the start. A job that was running is recovered or marked as failed."""
    for meta_path in Path(OUTPUT_DIR).glob("*/job_meta.json"):
        job_id = meta_path.parent.name
        try:
            with meta_path.open(encoding="utf-8") as file:
                job = json.load(file)
        except (OSError, ValueError):
            continue
        if not isinstance(job, dict):
            continue
        if job.get("status") in {"pending", "processing"}:
            try:
                with meta_path.with_name("results.json").open(encoding="utf-8") as file:
                    results = json.load(file)
            except (OSError, ValueError):
                results = None
            if isinstance(results, list):
                job.update(status="awaiting_assignment", progress=len(results), total=len(results))
            else:
                job.update(status="failed", error="Processing was interrupted. Start a new job.")
            jobs_db[job_id] = job
            save_job_meta(job_id)
        else:
            jobs_db[job_id] = job


def latest_job(project_name, *, finished=False, before=None):
    """The newest job of a project. Jobs of older versions without a date count as oldest."""
    def started(job):
        try:
            return datetime.fromisoformat(job["created_at"]).timestamp()
        except (KeyError, ValueError, TypeError):
            return 0

    jobs = (job for job_id, job in list(jobs_db.items())
            if job.get("project") == project_name and not job.get("detached") and job_id != before
            and (not finished or job["status"] in {"awaiting_assignment", "completed"}))
    return max(jobs, key=started, default=None)


def load_results(job):
    """Only accept a complete, one-to-one list of project PDFs and generated files."""
    try:
        results = json.loads((Path(OUTPUT_DIR) / job["id"] / "results.json").read_bytes())
    except (OSError, ValueError):
        return []
    if not isinstance(results, list):
        return []
    files = {}
    for row in results:
        if not isinstance(row, dict):
            return []
        name, temp = row.get("original_filename"), row.get("temp_file")
        if not all(isinstance(f, str) and pdf_filename(f) for f in (name, temp)):
            return []
        files[name] = temp
    if len(files) != len(results) or len(set(files.values())) != len(results):
        return []
    if "part_files" in job and files != job["part_files"]:
        return []
    if isinstance(job.get("inputs"), dict) and files.keys() != job["inputs"].keys():
        return []
    return results


class ReviewEdit(ConfirmedAssignment):
    original_filename: str
    temp_file: str
    reviewed: StrictBool = False
    excluded: StrictBool = False


def reviewed_results(job, edits):
    """Apply only editable fields, preserving the server's evidence, page counts and score order."""
    results = load_results(job)
    by_name = {edit.original_filename: edit for edit in edits}
    if not results or len(results) != len(edits) or len(by_name) != len(results):
        raise ValueError("The review must contain every part exactly once")
    for row in results:
        edit = by_name.get(row["original_filename"])
        if edit is None or edit.temp_file != row["temp_file"]:
            raise ValueError("The review does not match the processed PDFs")
        row.update(edit.model_dump(exclude_unset=True, exclude={"original_filename", "temp_file"}))
    return results


def store_review(job, results):
    """Review flags alone do not change a ZIP. Selections and labels do."""
    def included(rows):
        return {row["temp_file"]: tuple(row.get(field) or "" for field in ASSIGNMENT_FIELDS)
                for row in rows if not row.get("excluded")}

    if job.get("result_file") and included(load_results(job)) != included(results):
        # Record this first. A failed save must not advertise the old ZIP as current.
        job["zip_outdated"] = True
        save_job_meta(job["id"])
    write_job_json(Path(OUTPUT_DIR) / job["id"] / "results.json", results)


def delete_job_files(job, output_dir):
    job_id = job["id"]
    job_dir = Path(output_dir) / job_id
    if job_dir.is_dir():
        shutil.rmtree(job_dir)
    result = job.get("result_file") or f"export-{job_id}.zip"
    if Path(result).name == result and result.endswith(".zip"):
        (Path(output_dir) / result).unlink(missing_ok=True)


def confirm_reviewed_parts(job, results, project_path):
    """Keep parts reviewed in the newest job with the project, so that the next run knows them."""
    inputs = job.get("inputs")
    assignments = job.get("assignments")
    if not isinstance(assignments, dict):
        return  # Older jobs have no baseline for detecting a more recent correction.
    if latest_job(job["project"]) is not job or not isinstance(inputs, dict) or not os.path.isdir(project_path):
        return
    reviewed = {}
    for result in results:
        name, fields = result.get("original_filename"), normalize_assignment(result)
        if result.get("reviewed") is True and fields and name in inputs:
            reviewed[name] = fields
    with project_voice_lock(project_path, replacing=True):
        for name, fields in reviewed.items():
            path = Path(project_path) / name
            if (not path.is_file() or ReviewSource.load(path).revision != inputs[name]
                    or assignments.get(name) == fields
                    or load_confirmed_assignment(project_path, name) != assignments.get(name)):
                continue
            update_confirmed_assignment(project_path, name, fields)
            assignments[name] = fields
    save_job_meta(job["id"])


def _reuse_finished_part(previous_dir, previous, confirmed, job_dir):
    """Copy the unchanged pages of the previous job. Only the assignment may differ."""
    source = Path(previous_dir) / previous["temp_file"]
    uid = uuid.uuid4().hex
    try:
        if source.is_symlink() or not source.is_file():
            return None
        shutil.copyfile(source, Path(job_dir) / f"{uid}.pdf")
        thumbnail = source.with_name(f"{source.stem}_thumb.jpg")
        if not thumbnail.is_symlink() and thumbnail.is_file():
            shutil.copyfile(thumbnail, Path(job_dir) / f"{uid}_thumb.jpg")
    except OSError:
        return None
    kept = {key: value for key, value in previous.items() if key not in ("reviewed", "duplicate_of")}
    return {**kept, **confirmed, "temp_file": f"{uid}.pdf", "assignment_source": "confirmed"}


def _finished_pages(source_path, req, preparation, do_split, on_stained=None):
    return processor.process_pdf_document_pct(
        source_path,
        base_rotation=req.rotation,
        do_split=do_split,
        crop_x=req.crop["x"],
        crop_y=req.crop["y"],
        crop_w=req.crop["width"],
        crop_h=req.crop["height"],
        auto_deskew_after=req.auto_deskew,
        auto_contrast=req.auto_enhance,
        remove_white_pages=req.remove_white_pages,
        auto_tight_crop=req.auto_tight_crop,
        clean_scans=req.clean_scans,
        jpeg_quality=req.jpeg_quality,
        output_format=req.output_format,
        page_scale=req.page_scale,
        preparation=preparation,
        on_stained=on_stained,
    )


def _process_single_file(filename, project_path, job_dir, req, previous=None):
    """Process a single PDF file: render, crop, enhance, OCR, save.

    A voice confirmed in the split dialog keeps its confirmed fields, including
    intentionally empty ones. OCR only suggests assignments for other PDFs.
    """
    source_path = os.path.join(project_path, filename)

    record = load_voice_record(project_path, filename) or {}
    confirmed = normalize_assignment(record.get("assignment"))
    if previous and confirmed:
        reused = _reuse_finished_part(*previous, confirmed, job_dir)
        if reused:
            return reused
    preparation = ReviewSource.load(Path(source_path)).plan
    already_cut = record.get("source_regions") or preparation.cuts()
    out_bytes, first_page_cropped = _finished_pages(source_path, req, preparation, req.do_split and not already_cut)

    uid = uuid.uuid4().hex
    temp_filename = f"{uid}.pdf"
    with open(os.path.join(job_dir, temp_filename), "wb") as pf:
        pf.write(out_bytes)

    raw_text = ""
    mapped_info = {"instrument": "Unknown", "voice": "", "key": ""}

    source = read_source(project_path, filename) if confirmed is None else None
    if source:
        suggestion = suggest_part(
            source_path, source, req.target_language,
            read_scan=(lambda: processor.read_header_ocr(first_page_cropped)) if first_page_cropped is not None else None,
        )
    if first_page_cropped is not None:
        if confirmed is None and not source:
            mapped_info, raw_text = processor.extract_instrument_name_ocr(
                first_page_cropped, target_language=req.target_language
            )
        img_preview = io.BytesIO()
        first_page_cropped.save(img_preview, format="JPEG", quality=85)
        with open(os.path.join(job_dir, f"{uid}_thumb.jpg"), "wb") as imf:
            imf.write(img_preview.getvalue())

    with fitz.open(stream=out_bytes, filetype="pdf") as document:
        page_count = document.page_count
    result = {
        "page_count": page_count,
        "original_filename": filename,
        "temp_file": temp_filename,
        "raw_ocr": raw_text,
        "instrument": mapped_info["instrument"],
        "voice": mapped_info["voice"],
        "key": mapped_info["key"],
        "assignment_source": "ocr",
    }
    if source:
        result.update(suggestion, source_digest=source["digest"])
    if confirmed is not None:
        result.update(confirmed, assignment_source="confirmed")
    return result


def active_pdfs(project_path):
    """The project PDFs an export job reads, by name and revision (content and preparation). Sources that
    were split are left out; their parts are read instead."""
    return {
        f: ReviewSource.load(Path(project_path) / f).revision for f in sorted(os.listdir(project_path))
        if pdf_filename(f) and not split_source_marker(project_path, f).is_file()
    }


def _score_order(project_path, filename):
    """Parts of a split score in the order of the score instead of the alphabet."""
    record = load_voice_record(project_path, filename) or {}
    source, pages = record.get("source"), record.get("pages")
    return (source, min(pages), filename) if source and pages else (filename, -1, filename)


def outdated_inputs(job, project_path):
    """Names of PDFs added, removed, changed or assigned differently since the job read them."""
    inputs = job.get("inputs")
    if not isinstance(inputs, dict) or not os.path.isdir(project_path):
        return []  # Jobs of older versions did not record their inputs.
    current = active_pdfs(project_path)
    changed = {name for name in inputs.keys() | current.keys() if inputs.get(name) != current.get(name)}
    assignments = job.get("assignments")
    if isinstance(assignments, dict):  # Not recorded by older versions.
        changed |= {name for name in current
                    if load_confirmed_assignment(project_path, name) != assignments.get(name)}
    return sorted(changed)


def background_export_task(job_id: str, project_name: str, req: ExportJobRequest):
    try:
        project_path = os.path.join(UPLOAD_DIR, project_name)
        job_dir = os.path.join(OUTPUT_DIR, job_id)
        os.makedirs(job_dir, exist_ok=True)

        jobs_db[job_id]["status"] = "processing"

        with project_voice_lock(project_path), ThreadPoolExecutor(max_workers=_MAX_WORKERS) as pool:
            inputs = active_pdfs(project_path)
            jobs_db[job_id]["inputs"] = inputs
            jobs_db[job_id]["assignments"] = {
                name: fields for name in inputs if (fields := load_confirmed_assignment(project_path, name))
            }
            pdf_files = sorted(inputs, key=lambda name: _score_order(project_path, name))
            # Pages of the last run whose PDF, preparation and settings are the same.
            last = latest_job(project_name, finished=True, before=job_id)
            same = {}
            if last and isinstance(last.get("inputs"), dict):
                same = {row["original_filename"]: row for row in load_results(last)
                        if last["inputs"][row["original_filename"]] == inputs.get(row["original_filename"])}
            # Older jobs can carry exclusions forward, but lack an independent record of the page files.
            can_reuse = last and last.get("part_files") and last.get("page_settings") == req.page_settings()
            reusable = same if can_reuse else {}
            jobs_db[job_id]["total"] = len(pdf_files)
            jobs_db[job_id]["progress"] = 0

            results = []
            progress_lock = threading.Lock()

            def _on_done(future):
                with progress_lock:
                    jobs_db[job_id]["progress"] = jobs_db[job_id].get("progress", 0) + 1

            futures = []

            for filename in pdf_files:
                f = pool.submit(
                    _process_single_file, filename, project_path, job_dir, req,
                    (os.path.join(OUTPUT_DIR, last["id"]), reusable[filename]) if filename in reusable else None,
                )
                f.add_done_callback(_on_done)
                futures.append((filename, f))

            # Collect results in the order of the files
            seen = {}
            for filename, future in futures:
                result = future.result()  # A missing part must fail the job, never disappear silently.
                digest = result.pop("source_digest", None)
                if digest and digest in seen:
                    result["duplicate_of"] = seen[digest]
                elif digest:
                    seen[digest] = filename
                if same.get(filename, {}).get("excluded"):
                    result["excluded"] = True
                results.append(result)

        jobs_db[job_id]["part_files"] = {row["original_filename"]: row["temp_file"] for row in results}
        write_job_json(Path(job_dir) / "results.json", results)
        jobs_db[job_id]["status"] = "awaiting_assignment"
        for other, job in list(jobs_db.items()):
            if (job.get("project") == project_name and not job.get("detached")
                    and other != job_id and job.get("automatic")
                    and job["status"] in {"awaiting_assignment", "failed"} and not job.get("result_file")):
                try:
                    with project_voice_lock(Path(OUTPUT_DIR) / other, replacing=True):
                        if job.get("result_file"):  # A ZIP finished since the first check.
                            continue
                        delete_job_files(job, OUTPUT_DIR)
                        jobs_db.pop(other, None)
                except (BlockingIOError, FileNotFoundError):
                    # An editor or ZIP writer owns this job, or it was already removed.
                    continue

    except Exception as e:
        jobs_db[job_id]["status"] = "failed"
        jobs_db[job_id]["error"] = str(e)
    finally:
        if job_id in jobs_db:
            save_job_meta(job_id)


def pieces_export_task(job_id, project_path, req, entries):
    """Make the ZIP of a project where every PDF is a piece of its own. entries come from plan_pieces."""
    job = jobs_db[job_id]
    stained = []

    def content(entry):
        path = Path(project_path) / entry["source"]
        source = ReviewSource.load(path)
        if source.revision != entry["revision"]:
            raise ValueError(f"{entry['source']} changed. Start the export again.")
        if req.process_pages:
            return _finished_pages(str(path), req, source.plan, req.do_split and not source.plan.cuts(),
                                   on_stained=lambda: stained.append(entry["source"]))[0]
        return prepared_pdf(path, source.plan)

    def counted(contents):
        for pdf in contents:
            job["progress"] += 1
            yield pdf

    try:
        job.update(status="processing", total=len(entries), state=plan_state(entries))
        zip_name = f"export-{job_id}.zip"
        with project_voice_lock(project_path), ThreadPoolExecutor(max_workers=_MAX_WORKERS) as pool:
            try:
                write_pieces_zip(Path(OUTPUT_DIR) / zip_name, entries, counted(pool.map(content, entries)),
                                 combined=f"{Path(project_path).name} komplett" if req.combined_pdf else "")
            except Exception:
                pool.shutdown(cancel_futures=True)
                raise
        job.update(status="completed", result_file=zip_name,
                   stained=[entry["source"] for entry in entries if entry["source"] in stained])
    except Exception as exc:
        job.update(status="failed", error=str(exc))
    finally:
        save_job_meta(job_id)
