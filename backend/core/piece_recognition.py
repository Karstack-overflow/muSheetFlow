"""Read title, composer and arranger of all pieces of a project in the background."""
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import threading

from core.piece_details import UNREADABLE, load_piece_details, piece_source, save_piece_suggestion
from core.project_files import pdf_filename, project_voice_lock, split_source_marker
from core.title_recognition import suggest_piece

_WORKERS = min(4, os.cpu_count() or 1)  # Each one holds a 300 dpi page and runs Tesseract.
_running = set()
_starting = threading.Lock()


def piece_pdfs(project):
    return sorted(path for path in Path(project).iterdir()
                  if pdf_filename(path.name) and path.is_file() and not split_source_marker(project, path.name).exists())


def is_recognized(path):
    details = load_piece_details(path)
    return bool(details.prefix) or details.revision == piece_source(path).revision


def recognition_running(project):
    return str(project) in _running


def claim_recognition(project):
    """Reserve the project for one run. Two open windows must not read the same pages twice."""
    with _starting:
        if str(project) in _running:
            return False
        _running.add(str(project))
        return True


def _recognize(path):
    try:
        if is_recognized(path):
            return
        source = piece_source(path)
        try:
            suggestion = suggest_piece(path, source.plan)
        except Exception as exc:  # One unreadable page must not stop the others.
            print(f"Title recognition failed for {path.name}: {exc}")
            suggestion = UNREADABLE
        with project_voice_lock(path.parent):  # The PDF may be deleted meanwhile.
            if piece_source(path).revision == source.revision and not split_source_marker(path.parent, path.name).exists():
                save_piece_suggestion(path, source.revision, suggestion)
    except OSError:
        pass  # Deleted while it was read.


def recognize_pieces(project):
    """Read every PDF whose content or preparation is new. The caller has claimed the project."""
    try:
        with ThreadPoolExecutor(max_workers=_WORKERS) as pool:
            list(pool.map(_recognize, piece_pdfs(project)))
    finally:
        _running.discard(str(project))
