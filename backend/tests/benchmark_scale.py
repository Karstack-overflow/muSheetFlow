"""Reproducible mixed A4 score analysis and ZIP writing. Run in backend/."""
import argparse
import json
import resource
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from zipfile import ZipFile

import pymupdf as fitz

from benchmark_voices import _page_assignments
from core.export_package import PackageRequest, build_export_plan, write_export_zip
from core.voice_split import analyze_pdf_voices
from test_part_layouts import draw


def fixture(path, count):
    groups = []
    with fitz.open() as doc:
        for i in range(25):
            instrument = ("Clarinet", "Flute", "Trumpet", "Horn", "Trombone")[i // 5]
            voice = str(i % 5 + 1)
            groups.append(dict(instrument=instrument, voice=voice, key="", pages=[2 * i, 2 * i + 1]))
            with fitz.open() as sheet:
                draw(sheet.new_page(), ["Festival March", f"{instrument} {voice}", "Page 1/2"],
                     notes=2 * i, fontsize=22)
                image = sheet[0].get_pixmap(dpi=150, colorspace=fitz.csGRAY)
                page = doc.new_page()
                page.insert_image(page.rect, stream=image.tobytes("png"))
            draw(doc.new_page(), ["Page 2/2"], notes=2 * i + 1)
        for page in range(50, count):
            doc.fullcopy_page(page % 50)
        doc.save(path, deflate=True, garbage=3)
    return [dict(g, pages=[p + offset for p in g["pages"]])
            for offset in range(0, count, 50) for g in groups]


def usage():
    return sum(u.ru_utime + u.ru_stime for u in
               (resource.getrusage(resource.RUSAGE_SELF), resource.getrusage(resource.RUSAGE_CHILDREN)))


def measure(folder, n):
    path = folder / "score.pdf"
    groups = fixture(path, n)
    start, cpu = perf_counter(), usage()
    result = analyze_pdf_voices(str(path), target_language="English")
    elapsed, seconds = perf_counter() - start, usage() - cpu
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    current = _page_assignments(result["groups"], n)
    expected = _page_assignments(groups, n)
    assignments = {}
    with fitz.open(path) as doc:
        for i, group in enumerate(groups):
            name = f"part-{i}.pdf"
            assignments[name] = {k: group[k] for k in ("instrument", "voice", "key")}
            with fitz.open() as part:
                a, b = group["pages"]
                part.insert_pdf(doc, from_page=a, to_page=b)
                part.save(folder / name)
    request = PackageRequest(assignments=assignments)
    start = perf_counter()
    plan = build_export_plan("Festival March", folder, folder, request)
    write_export_zip(folder / "out.zip", folder, folder, plan["manifest"])
    duration = perf_counter() - start
    with ZipFile(folder / "out.zip") as archive:
        assert len(archive.namelist()) == len(set(archive.namelist())) == n // 2 + 1
        assert archive.testzip() is None
    print(json.dumps(dict(pages=n,seconds=round(elapsed, 2),cpu=round(seconds, 2),rss_mib=round(peak),
                          groups=len(result["groups"]), copies=len(result["duplicate_candidates"]),
                          incorrect=sum(a != b for a, b in zip(current, expected)),
                          reviews=sum(bool(g["review_reasons"]) for g in result["groups"]),
                          zip_seconds=round(duration, 3),zip_bytes=(folder / "out.zip").stat().st_size)), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pages", type=int, choices=(50, 100, 200, 300))
    with TemporaryDirectory() as directory:
        measure(Path(directory), parser.parse_args().pages)
