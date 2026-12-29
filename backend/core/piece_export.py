"""Pack pieces into one flat ZIP: a PDF per piece, named after its title, with its details as metadata."""
from hashlib import sha256
import json
import os
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

import pymupdf as fitz

from core.export_package import safe_component, unique_stems
from core.score_metadata import write_score_metadata
from core.title_recognition import FIELDS


def plan_pieces(pieces, in_order=False):
    """Give every piece a file name of its own. A piece without a title keeps the name of its PDF.

    Each piece has source, revision, title, composer, arranger, instrument and voice, and can have a
    number and a label for a numbered page without a title. in_order numbers the files by the names of
    their PDFs, which follow the book, instead of the numbers of the pieces."""
    if in_order:
        order = sorted(pieces, key=lambda piece: _reading_order(piece["source"]))
        positions = {piece["source"]: str(index) for index, piece in enumerate(order, 1)}
        pieces = [{**piece, "number": positions[piece["source"]]} for piece in pieces]
    digits = max([2, *(len(number) for piece in pieces for number in re.findall(r"\d+", piece.get("number", "")))])
    entries = []
    for piece in pieces:
        part = " ".join(filter(None, (piece["instrument"], piece["voice"])))
        title = piece["title"] or piece.get("label") or Path(piece["source"]).stem
        number = re.sub(r"\d+", lambda match: match[0].zfill(digits), piece.get("number", ""))
        prefix = f"{number} - " if number else piece.get("prefix", "")
        entries.append({**piece, "part": part, "stem": safe_component(prefix + title, "PDF")})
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


def _reading_order(path):
    """"2 - A" before "10 - B", numbered pieces before the others, "A" before "A (2)"."""
    name = Path(path).stem
    return [(0, int(part), "") if part.isdigit() else (1, 0, part.casefold()) for part in re.split(r"(\d+)", name) if part]


def _combined_pdf(folder, entries, title):
    """All pieces one after the other, with a bookmark for each."""
    with fitz.open() as book:
        bookmarks = []
        for index, entry in sorted(enumerate(entries), key=lambda item: _reading_order(item[1]["path"])):
            bookmarks.append([1, Path(entry["path"]).stem, len(book) + 1])
            with fitz.open(folder / f"{index}.pdf") as pdf:
                book.insert_pdf(pdf)
        book.set_toc(bookmarks)
        write_score_metadata(book, {"title": title})
        return book.tobytes(garbage=3, deflate=True)


def write_pieces_zip(output, entries, contents, combined=""):
    """Write the PDFs, given as an iterable of bytes in the order of the entries, and publish the finished ZIP.

    With a name for the combined PDF, the ZIP also gets all pieces in one file."""
    with TemporaryDirectory(dir=output.parent) as directory:
        staged = Path(directory) / "pieces.zip"
        with ZipFile(staged, "w", ZIP_DEFLATED) as archive:
            for index, (entry, content) in enumerate(zip(entries, contents, strict=True)):
                with fitz.open(stream=content, filetype="pdf") as pdf:
                    # Empty fields replace leftovers such as the name of a scanner.
                    write_score_metadata(pdf, {name: entry[name] for name in FIELDS}
                                         | ({"title": entry["label"]} if entry.get("label") else {}))
                    finished = pdf.tobytes()
                archive.writestr(entry["path"], finished)
                if combined:
                    (Path(directory) / f"{index}.pdf").write_bytes(finished)
            if combined:
                files = [{"stem": Path(entry["path"]).stem} for entry in entries] + [{"stem": safe_component(combined, "PDF")}]
                unique_stems(files, ())
                archive.writestr(f"{files[-1]['stem']}.pdf", _combined_pdf(Path(directory), entries, combined))
        os.replace(staged, output)
