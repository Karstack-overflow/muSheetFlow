from core.project_files import pdf_filename, project_voice_lock, split_source_marker
from core.pdf_preparation import ReviewSource
from core.voice_assignments import load_confirmed_assignment, load_voice_record, normalize_assignment
from core.score_import import read_source, suggest_part
from pydantic import BaseModel
import os
import uuid
import pymupdf as fitz
import json
import threading
from pathlib import Path
from tempfile import TemporaryDirectory
from concurrent.futures import ThreadPoolExecutor

class ExportJobRequest(BaseModel):
    rotation: int = 0
    do_split: bool = False
    crop: dict # x, y, width, height
    target_language: str = "Deutsch"
    auto_deskew: bool = True
    auto_enhance: bool = True
    remove_white_pages: bool = False
    auto_tight_crop: bool = False
    jpeg_quality: int = 70
    output_format: str = "A4 Portrait"

jobs_db = {}
DATA_DIR = os.getenv("DATA_DIR", "../data")
OUTPUT_DIR = os.path.join(DATA_DIR, "exports")
UPLOAD_DIR = os.path.join(DATA_DIR, "uploads")
os.makedirs(OUTPUT_DIR, exist_ok=True)

# Each worker holds a few 300 dpi pages, so more cores do not mean ever more workers.
_MAX_WORKERS = min(os.cpu_count() or 1, 8)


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


def load_jobs(*, recover_interrupted=False):
    for meta_path in Path(OUTPUT_DIR).glob("*/job_meta.json"):
        job_id = meta_path.parent.name
        if not recover_interrupted and jobs_db.get(job_id, {}).get("status") in {"pending", "processing"}:
            continue
        try:
            with meta_path.open(encoding="utf-8") as file:
                job = json.load(file)
        except (OSError, ValueError):
            continue
        if not isinstance(job, dict):
            continue
        if recover_interrupted and job.get("status") in {"pending", "processing"}:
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


def _process_single_file(filename, project_path, job_dir, req):
    """Process a single PDF file: render, crop, enhance, OCR, save.

    A voice confirmed in the split dialog keeps its confirmed fields, including
    intentionally empty ones. OCR only suggests assignments for other PDFs.
    """
    from core.processor import process_pdf_document_pct, extract_instrument_name_ocr, read_header_ocr
    import io

    source_path = os.path.join(project_path, filename)

    record = load_voice_record(project_path, filename) or {}
    preparation = ReviewSource.load(Path(source_path)).plan
    out_bytes, first_page_cropped = process_pdf_document_pct(
        source_path,
        base_rotation=req.rotation,
        do_split=req.do_split and not record.get("source_regions") and not preparation.cuts(),  # Already cut.
        crop_x=req.crop["x"],
        crop_y=req.crop["y"],
        crop_w=req.crop["width"],
        crop_h=req.crop["height"],
        target_language=req.target_language,
        auto_deskew_after=req.auto_deskew,
        auto_contrast=req.auto_enhance,
        remove_white_pages=req.remove_white_pages,
        auto_tight_crop=req.auto_tight_crop,
        jpeg_quality=req.jpeg_quality,
        output_format=req.output_format,
        preparation=preparation,
    )

    uid = uuid.uuid4().hex
    temp_filename = f"{uid}.pdf"
    with open(os.path.join(job_dir, temp_filename), "wb") as pf:
        pf.write(out_bytes)

    raw_text = ""
    mapped_info = {"instrument": "Unknown", "voice": "", "key": ""}
    confirmed = normalize_assignment(record.get("assignment"))

    source = read_source(project_path, filename) if confirmed is None else None
    if source:
        suggestion = suggest_part(
            source_path, source, req.target_language,
            read_scan=(lambda: read_header_ocr(first_page_cropped)) if first_page_cropped is not None else None,
        )
    if first_page_cropped is not None:
        if confirmed is None and not source:
            mapped_info, raw_text = extract_instrument_name_ocr(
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
            pdf_files = list(inputs)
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
                    _process_single_file, filename, project_path, job_dir, req
                )
                f.add_done_callback(_on_done)
                futures.append((filename, f))

            # Collect results in original filename order
            seen = {}
            for filename, future in futures:
                result = future.result()  # A missing part must fail the job, never disappear silently.
                digest = result.pop("source_digest", None)
                if digest and digest in seen:
                    result["duplicate_of"] = seen[digest]
                elif digest:
                    seen[digest] = filename
                results.append(result)

        write_job_json(Path(job_dir) / "results.json", results)
        jobs_db[job_id]["status"] = "awaiting_assignment"

    except Exception as e:
        jobs_db[job_id]["status"] = "failed"
        jobs_db[job_id]["error"] = str(e)
    finally:
        if job_id in jobs_db:
            save_job_meta(job_id)
