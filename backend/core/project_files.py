"""Keep uploaded sources intact and separate them from generated voices."""
from contextlib import contextmanager
import fcntl
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

import pymupdf as fitz


def pdf_filename(filename):
    return (
        bool(filename) and filename.lower().endswith(".pdf")
        and not any(char in filename for char in "/\\\x00")
    )


def save_uploaded_pdf(stream, target, *, limit=None):
    # Link a complete file atomically. The target is never overwritten, even
    # when two uploads use the same name at the same time.
    with NamedTemporaryFile(dir=target.parent) as temp:
        size = 0
        while chunk := stream.read(1024 * 1024):
            size += len(chunk)
            if limit is not None and size > limit:
                raise ValueError("PDF upload size limit exceeded")
            temp.write(chunk)
        temp.flush()
        with fitz.open(temp.name) as document:
            if not document.is_pdf or document.needs_pass or not document.page_count:
                raise ValueError("Upload must be a readable, non-empty PDF")
        os.link(temp.name, target)
        return size


def split_source_marker(project_path, filename):
    return Path(project_path) / ".split-sources" / filename


def mark_split_source(project_path, filename):
    marker = split_source_marker(project_path, filename)
    marker.parent.mkdir(exist_ok=True)
    marker.touch()


@contextmanager
def project_voice_lock(project_path, *, replacing=False):
    """Keep exports on one set of input PDFs while a split replaces them."""
    with (Path(project_path) / ".voice-split.lock").open("a") as lock:
        mode = fcntl.LOCK_EX | fcntl.LOCK_NB if replacing else fcntl.LOCK_SH
        fcntl.flock(lock, mode)
        yield
