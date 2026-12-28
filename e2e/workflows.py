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
    new_project = button(page, "New Score Project")
    page.get_by_role("heading", level=1).first.wait_for()
    if new_project.is_visible():
        new_project.click()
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
    # Use the actual prepared-page endpoint, including both pages in comparison mode.
    sheet = page.locator('img[src*="/voice-preview/"]')
    expect(sheet).to_have_count(1)
    page.wait_for_function("""() => document.querySelector('img[src*="/voice-preview/"]')?.naturalWidth > 700""")
    button(page, "Compare pages").click()
    expect(sheet).to_have_count(2)
    button(page, "Page 2").click()
    expect(button(page, "New part from page 2")).to_be_visible()
    button(page, "Page 1").click()
    button(page, "Zoom in").click()
    expect(button(page, "125%")).to_be_visible()
    button(page, "Compare pages").click()
    button(page, "Enlarge page 1").click()
    expect(page.get_by_role("dialog")).to_be_visible()
    page.keyboard.press("Escape")
    expect(page.get_by_role("dialog")).to_have_count(0)
    part.focus()
    part.press("ArrowRight")
    expect(sheet).to_have_attribute("alt", "Page 1")
    part.fill("2")
    part.press("Tab")
    button(page, "To the overview").click()
    expect(button(page, "Resume review")).to_be_visible()
    page.goto(URL + "/projects")
    page.get_by_role("link", name="Resume review").click()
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
    expect(dialog).to_contain_text("2 folders")
    # Inspect the processed PDF, return to the same plan and verify the actual ZIP.
    dialog.get_by_role("button", name="Testwerk - Horn 2.pdf").click()
    enlarged = page.get_by_role("dialog", name="4 Trumpet-Horn/Testwerk - Horn 2.pdf")
    expect(enlarged).to_be_visible()
    button(enlarged, "Next page").click()
    expect(enlarged.get_by_role("img", name="Page 2 of 2")).to_be_visible()
    page.keyboard.press("Escape")
    button(dialog, "Back to selection").click()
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


def review_queue(page):
    upload(page, "Queue", "One piece, many parts", {"Set.pdf": pdf("Horn 1 in F", "", "Oboe", "Trumpet 1 in Bb", "")})
    page.get_by_role("tab", name="Parts", exact=True).click()
    button(page, "Split by voices").click()
    queue = page.get_by_role("navigation", name="Parts")
    selected = queue.locator('[aria-current="true"]')
    expect(selected).to_contain_text("Horn", timeout=60000)
    button(queue, "Open only (2)").click()
    expect(queue.locator("[aria-current]")).to_have_count(2)
    page.keyboard.press("ArrowRight")
    expect(button(page, "New part from page 2")).to_be_visible()
    button(page, "Leave out page 2").click()
    button(page, "Take back page 2").click()
    page.keyboard.press("ArrowDown")
    expect(selected).to_contain_text("Page 4–5")
    page.keyboard.press("ArrowUp")
    expect(selected).to_contain_text("Horn")
    button(page, "Confirm and next").click()
    expect(selected).to_contain_text("Page 4–5")
    expect(queue.locator("[aria-current]")).to_have_count(1)
    page.keyboard.press("Enter")
    expect(page.get_by_text("No open parts", exact=True)).to_be_visible()
    expect(queue.locator("[aria-current]")).to_have_count(3)
    expect(button(page, "Create 3 parts")).to_be_visible()
    button(page, "Review again").click()
    expect(button(page, "Confirm part")).to_be_visible()
    for width, height in [(820, 1024), (390, 844), (320, 680)]:
        page.set_viewport_size({"width": width, "height": height})
        page.wait_for_timeout(250)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
        expect(selected).to_be_in_viewport()
    page.set_viewport_size({"width": 1280, "height": 720})
    button(page, "To the overview").click()
    expect(button(page, "Resume review")).to_be_visible()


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


def book(page):
    upload(page, "Book", "One part, many pieces", {"Book.pdf": pdf("Winter", "", "Summer")})
    page.get_by_role("tab", name="Prepare", exact=True).click()
    button(page, "Find pieces").click()
    queue = page.get_by_role("navigation", name="Prepared pages")
    expect(button(queue, "2 Continuation")).to_be_visible(timeout=60000)
    page.set_viewport_size({"width": 390, "height": 844})
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.set_viewport_size({"width": 1280, "height": 720})
    button(queue, "3 New piece").click()
    cut = page.get_by_role("checkbox", name="Another piece starts below")
    cut.click()
    expect(page.get_by_role("slider")).to_be_visible()
    expect(button(page, "Create 3 pieces")).to_be_visible()
    cut.click()
    button(page, "Create 2 pieces").click()
    expect(page.get_by_text("Book_001.pdf", exact=True)).to_be_visible()
    expect(page.get_by_text("Book_002.pdf", exact=True)).to_be_visible()
    expect(page.get_by_text("Book.pdf", exact=True)).to_have_count(0)
    for i, title in enumerate(("Winter", "Summer"), 1):
        row = page.get_by_role("listitem").filter(has_text=f"Book_{i:03}.pdf")
        expect(button(row, "This is right")).to_be_enabled(timeout=60000)
        field = row.get_by_label("Title", exact=True)
        field.fill(title)
        field.press("Enter")
        button(row, "This is right").click()
        expect(row.get_by_text("Checked", exact=True)).to_be_visible()
    button(page, "Continue to the ZIP").click()
    button(page, "Create ZIP").click()
    with download(page) as archive:
        assert sorted(archive.namelist()) == ["Summer.pdf", "Winter.pdf"]
        with pymupdf.open(stream=archive.read("Winter.pdf")) as doc:
            assert len(doc) == 2
    page.get_by_role("tab", name="Prepare", exact=True).click()
    button(page, "Review boundaries").click()
    expect(button(queue, "2 Continuation")).to_be_visible()


def church_book(page):
    upload(page, "Hymns", "One part, many pieces", {"Hymns.pdf": pdf("Winter", "Summer")})
    page.get_by_role("tab", name="Prepare", exact=True).click()
    button(page, "Change").click()
    page.get_by_role("combobox", name="Page size in the ZIP").click()
    page.get_by_role("option", name="All pages on A5", exact=True).click()
    button(page, "Church book").click()
    apply = button(page, "Use pages (2)")
    number = page.get_by_role("spinbutton", name="Page number")
    number.fill("2")
    expect(apply).to_be_disabled()
    button(page, "Renumber from here").click()
    apply.click()
    expect(page.get_by_label("Title", exact=True).first).to_have_value("Kirchenbuch Seite 2")
    button(page, "Compare with a list").click()
    page.get_by_role("dialog").get_by_role("textbox").fill("3 Kirchenbuch Seite 3\n9 Largo")
    button(page, "Compare").click()
    expect(page.get_by_role("dialog").get_by_text("9 Largo")).to_be_visible()
    page.keyboard.press("Escape")
    button(page, "Continue to the ZIP").click()
    page.get_by_text("Add one PDF with everything", exact=True).click()
    button(page, "Create ZIP").click()
    with download(page) as archive:
        assert archive.namelist() == [
            "02 - Kirchenbuch Seite 2.pdf", "03 - Kirchenbuch Seite 3.pdf", "Hymns komplett.pdf"]
        with pymupdf.open(stream=archive.read("Hymns komplett.pdf")) as doc:
            assert [entry[1] for entry in doc.get_toc()] == ["02 - Kirchenbuch Seite 2", "03 - Kirchenbuch Seite 3"]
        for name in archive.namelist()[:2]:
            with pymupdf.open(stream=archive.read(name)) as doc:
                assert len(doc) == 1
                assert (round(doc[0].rect.width), round(doc[0].rect.height)) == (420, 595)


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
                church_book(page)
                print("Numbered church book passed")
                book(page)
                print("Part book passed")
                parts(page, Path(data))
                print("One piece, many parts passed")
                review_queue(page)
                print("Review workspace passed")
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
