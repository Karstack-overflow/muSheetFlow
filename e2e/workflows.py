"""Optional end-to-end checks using the built SPA, FastAPI and synthetic PDFs."""

import json
import os
from pathlib import Path
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from playwright.sync_api import expect, sync_playwright
import pymupdf

ROOT = Path(__file__).resolve().parents[1]
PORT = 18345
URL = f"http://127.0.0.1:{PORT}"


def pdf(*headers):
    with pymupdf.open() as doc:
        for header in headers:
            page = doc.new_page()
            if header:
                page.insert_text((50, 40), header, fontsize=16)
            for system in range(6):
                for line in range(5):
                    y = 140 + system * 110 + line * 8
                    page.draw_line((50, y), (540, y), width=0.8)
        return doc.tobytes()


def button(page, name):
    return page.get_by_role("button", name=name, exact=True)


def upload(page, project, workflow, files):
    page.goto(URL + "/projects")
    page.get_by_text(workflow, exact=True).click()
    page.get_by_label("Name of the project").fill(project)
    button(page, "Create project").click()
    page.locator("input[type=file]:not([webkitdirectory])").set_input_files([
        {"name": name, "mimeType": "application/pdf", "buffer": data} for name, data in files.items()
    ])
    for name in files:
        page.get_by_text(name, exact=True).wait_for()


def download(page):
    with page.expect_download() as output:
        button(page, "Download ZIP").click()
    return ZipFile(output.value.path())


def parts(page, data):
    original = pdf("Horn 1 in F", "", "Oboe")
    upload(page, "Testwerk", "One piece, many parts", {"Set.pdf": original})
    page.get_by_role("tab", name="Parts", exact=True).click()
    button(page, "Split by voices").click()
    part = page.get_by_label("Part", exact=True)
    expect(part).to_have_value("1", timeout=60000)
    part.fill("2")
    part.press("Tab")
    button(page, "To the overview").click()
    button(page, "Resume review").click()
    expect(part).to_have_value("2")
    button(page, "Create 2 parts").click()
    dialog = page.get_by_role("dialog")
    expect(dialog).to_contain_text("Horn 2")
    button(dialog, "Back to review").click()
    assert not list((data / "uploads/Testwerk").glob("Set_*.pdf"))
    button(page, "Create 2 parts").click()
    button(dialog, "Confirm and create").click()
    button(page, "Continue to the ZIP").click()
    button(page, "Create ZIP").click()
    button(dialog, "Continue to contents").click()
    expect(dialog).to_contain_text("Testwerk - Horn 2.pdf")
    button(dialog, "Create ZIP").click()
    with download(page) as archive:
        paths = {part["path"] for part in json.loads(archive.read("manifest.json"))["voices"]}
        expected = {"4 Trumpet-Horn/Testwerk - Horn 2.pdf": 2, "1 Flute-Oboe/Testwerk - Oboe.pdf": 1}
        assert paths == set(expected), paths
        assert sorted(archive.namelist()) == sorted([*expected, "manifest.json"])
        for path, count in expected.items():
            with pymupdf.open(stream=archive.read(path)) as doc:
                assert len(doc) == count and doc.metadata["title"] == "Testwerk"
    assert (data / "uploads/Testwerk/Set.pdf").read_bytes() == original


def pieces(page):
    upload(page, "Horn", "One part, many pieces", {"First.pdf": pdf("Morning"), "Second.pdf": pdf("Evening")})
    page.get_by_label("Instrument", exact=True).fill("Horn")
    page.keyboard.press("Tab")
    page.get_by_role("tab", name="Check", exact=True).click()
    for name, title in [("First.pdf", "Sunrise"), ("Second.pdf", "Sunset")]:
        row = page.get_by_role("listitem").filter(has_text=name)
        confirm = button(row, "This is right")
        expect(confirm).to_be_enabled(timeout=60000)
        field = row.get_by_label("Title", exact=True)
        field.fill(title)
        field.press("Enter")
        confirm.click()
        expect(row.get_by_text("Checked", exact=True)).to_be_visible()
    button(page, "Continue to the ZIP").click()
    button(page, "Create ZIP").click()
    with download(page) as archive:
        assert sorted(archive.namelist()) == ["Sunrise.pdf", "Sunset.pdf"]
        for name in archive.namelist():
            with pymupdf.open(stream=archive.read(name)) as doc:
                assert doc.metadata["title"] == Path(name).stem
                assert doc[0].get_drawings()


def main():
    static = ROOT / "frontend/dist"
    if not (static / "index.html").exists():
        raise SystemExit("Build the frontend first")
    with TemporaryDirectory() as data, socket.socket() as sock, sync_playwright() as playwright:
        # Bind before launching to avoid running test uploads against an existing instance.
        sock.bind(("127.0.0.1", PORT))
        sock.listen()
        server = subprocess.Popen(
            [os.getenv("BACKEND_PYTHON", sys.executable), "-m", "uvicorn", "main:app",
             "--fd", str(sock.fileno()), "--log-level", "warning"],
            cwd=ROOT / "backend", pass_fds=(sock.fileno(),),
            env={**os.environ, "DATA_DIR": data, "STATIC_DIR": str(static)},
        )
        try:
            browser = playwright.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
            page = browser.new_page(locale="en-US")
            page.set_default_timeout(60000)
            try:
                parts(page, Path(data))
                print("One piece, many parts passed")
                pieces(page)
                print("One part, many pieces passed")
            except Exception:
                print(page.locator("body").inner_text())
                raise
            finally:
                browser.close()
        finally:
            server.terminate()
            server.wait(timeout=15)


if __name__ == "__main__":
    main()
