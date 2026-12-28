"""Pack pieces into one flat ZIP: a PDF per piece, named after its title, with its details as metadata."""
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

import pymupdf as fitz

from core.export_package import safe_component, unique_stems
from core.score_metadata import write_score_metadata
from core.title_recognition import FIELDS


def plan_pieces(pieces):
    """Give every piece a file name of its own. A piece without a title keeps the name of its PDF.

    Each piece has source, revision, title, composer, arranger, instrument and voice."""
    entries = []
    for piece in pieces:
        part = " ".join(filter(None, (piece["instrument"], piece["voice"])))
        title = piece["title"] or Path(piece["source"]).stem
        entries.append({**piece, "part": part, "stem": safe_component(piece.get("prefix", "") + title, "PDF")})
    unique_stems(entries, ("part",))
    for entry in entries:
        entry["path"] = f"{entry.pop('stem')}.pdf"
    return entries


def plan_state(entries):
    """Changes with everything that decides what the ZIP contains."""
    return sha256(json.dumps(entries, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def prepared_pdf(path, preparation):
    """The pages as uploaded, only cut and turned as prepared. They are not drawn again."""
    with fitz.open(path) as pdf:
        preparation.apply(pdf)
        return pdf.tobytes(garbage=3, deflate=True)


def write_pieces_zip(output, entries, contents):
    """Write the PDFs, given as an iterable of bytes in the order of the entries, and publish the finished ZIP."""
    with TemporaryDirectory(dir=output.parent) as directory:
        staged = Path(directory) / "pieces.zip"
        with ZipFile(staged, "w", ZIP_DEFLATED) as archive:
            for entry, content in zip(entries, contents, strict=True):
                with fitz.open(stream=content, filetype="pdf") as pdf:
                    # Empty fields replace leftovers such as the name of a scanner.
                    write_score_metadata(pdf, {name: entry[name] for name in FIELDS})
                    archive.writestr(entry["path"], pdf.tobytes())
        os.replace(staged, output)
