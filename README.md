# muSheetFlow

A full-stack application for processing and organizing music sheet documents. It helps musicians and orchestras upload PDF sheet music, extract instrument information via OCR, apply transformations, and export standardized results.

[Anleitung für Notenwarte – Prüfung, Korrektur, ZIP und Sicherung](docs/notenwart.md)

## About this fork

This project builds on [3engel/muSheetFlow](https://github.com/3engel/muSheetFlow) and is
developed independently. Thanks to 3engel for the foundation. This version focuses on
wind bands and their librarians: it splits full sets into parts, reads clefs, finds
printed copies, guides through the review and exports a ZIP sorted by register. It also
ships a native ARM64 image. Its version numbers start at 2.0.0 and are separate from the
original project's. Like the original, it is licensed under the [GPL-3.0](LICENSE).

## Features

- **Project-based PDF management** — Upload and organize sheet music into projects
- **OCR instrument extraction** — Automatically detect instrument names from sheet headers (English, German, Italian)
- **Page transformations** — Rotation, splitting (left/right pages), cropping, deskewing, formatting, and contrast enhancement
- **Instrument mapping** — Standardize multilingual instrument names with key and voice detection
- **PDF preparation** — Rotate, cut and trim every PDF in one step with a preview and per-sheet exceptions. The whole page is kept by default
- **Voice splitting** — Suggest instrument, part, key and clef, review the page groups and create separate PDFs that retain the source PDF's embedded title and author when available
- **Export pipeline** — Generate enhanced PDFs with searchable text layers
- **ZIP by register** — One folder per register with a `manifest.json`; the part list is also available as CSV
- **Automatic processing** — Finished parts are made when the ZIP step opens; unchanged confirmed parts are reused
- **Job tracking** — Background processing with real-time progress monitoring

## Tech Stack

| Layer          | Technologies                                                        |
| -------------- | ------------------------------------------------------------------- |
| **Frontend**   | React, TypeScript, TanStack Router & Query, Tailwind CSS, Shadcn UI |
| **Backend**    | FastAPI, PyMuPDF, Tesseract OCR, OpenCV, Pillow                     |
| **Infra**      | Docker Compose                                                      |

## Getting Started

### Prerequisites

- Docker & Docker Compose **or**
- Linux with Python 3.15 + Node.js 22 + Tesseract OCR (`apt install tesseract-ocr tesseract-ocr-deu tesseract-ocr-eng tesseract-ocr-ita tesseract-ocr-fra`)

### Run with Docker (production)

The app ships as a single image: FastAPI serves the API under `/api` and the built frontend.

The CI builds this image after the tests pass and publishes it to the GitHub
Container Registry of the repository: `latest` for every push to `master`, and
`1.2.0` and `1.2` for a tag `v1.2.0`. Pull requests only check that it builds.

```bash
docker compose -f docker-compose.prod.yml pull     # ghcr.io/karstack-overflow/musheetflow:latest
docker compose -f docker-compose.prod.yml up -d
```

- App: http://localhost:3000
- Update: run the same two commands again; the data in `./data` is kept.
- Another image, such as a version tag or another fork: set
  `MUSHEETFLOW_IMAGE=ghcr.io/<owner>/musheetflow:<tag>` in a `.env` file next to
  the compose file.
- Build locally instead: `./docker-build.sh` (same name, or `MUSHEETFLOW_IMAGE`).

GitHub publishes a new package as private. Either make it public under the
package settings (*Packages → musheetflow → Package settings → Change visibility*),
or log in on the server first with a token that may read packages:
`docker login ghcr.io -u <github user>`.

### Docker on ARM64

The native ARM64 image is published as `ghcr.io/karstack-overflow/musheetflow:arm64`.
To use it with production Compose, set `MUSHEETFLOW_IMAGE=ghcr.io/karstack-overflow/musheetflow:arm64`
in the `.env` file next to the compose file. Then pull the image and recreate the container in
the same project directory so it keeps the existing data mount.

### Test a feature branch locally

A feature branch push does not update the published image. From a separate
checkout of the branch, build a local image and start it with an isolated volume.
The service has no built-in sign-in. Keep it on a trusted network.

```bash
docker build -t musheetflow:review .
docker volume create musheetflow-review
docker run --rm -p 127.0.0.1:3001:8000 -v musheetflow-review:/app/data musheetflow:review
```

Open http://127.0.0.1:3001. Stop with Ctrl+C. The named volume retains the
test data and stays separate from the production Compose directory.

### Run with Podman Quadlet (server)

Create `~/.config/containers/systemd/musheetflow.container` (rootful: `/etc/containers/systemd/`):

```ini
[Unit]
Description=muSheetFlow
Wants=network-online.target
After=network-online.target

[Container]
Image=ghcr.io/karstack-overflow/musheetflow:latest
ContainerName=muSheetFlow
AutoUpdate=registry
PublishPort=3000:8000
Volume=/path/to/musheetflow/data:/app/data:Z
Environment=DATA_DIR=/app/data

[Service]
Restart=always

[Install]
WantedBy=default.target
```

Behind a reverse proxy, drop `PublishPort` and attach the container to the proxy's network instead; the app listens on port 8000.

```bash
systemctl --user daemon-reload                                   # rootful: without --user
systemctl --user start musheetflow
```

Logs: `journalctl --user -u musheetflow -f`

### Run with Docker Compose (development, hot reload)

```bash
docker compose up --build
```

- Backend: http://localhost:8000
- Frontend: http://localhost:3000

### Local Development

```bash
# Backend
cd backend
pip install -r requirements.txt
uvicorn api:app --reload

# Frontend (separate terminal)
cd frontend
npm ci
npm run dev
```

Or start both at once:

```bash
cd frontend && npm run start-all
```

### Checks before submitting changes

Run from the repository root with a Python virtual environment activated and
the OCR language packs installed. Use synthetic PDFs for regression tests.

```bash
python -m pip install -r backend/requirements.txt pytest httpx
(cd backend && python -m pytest -q tests)
(cd frontend && npm ci && npm run lint && npm test && npx tsc -b && npm run build)
```

For a manual smoke test, upload a synthetic two-page score, edit a voice,
close the review and reopen it. Check that the draft resumes. Split, correct
the voice on the same source and split again. Start a new job. Check the ZIP
preview, PDF names and manifest for the corrected part only.

## Project Structure

```
muSheetFlow/
├── Dockerfile                  # Single production image (frontend build + backend)
├── docker-compose.yml          # Development setup
├── docker-compose.prod.yml     # Production setup
├── backend/
│   ├── main.py                 # Production entrypoint (API under /api + frontend)
│   ├── api.py                  # Project & file endpoints
│   ├── api_jobs.py             # Job processing endpoints
│   ├── core/
│   │   ├── processor.py        # PDF/image transformation pipeline
│   │   ├── mapping.py          # Instrument name standardization
│   │   ├── part_options.py     # Transpositions and clefs offered in the reviews
│   │   ├── part_labels.py      # Part labels in headers and OCR text
│   │   ├── pdf_preparation.py  # Per-sheet layout for analysis, preview and splitting
│   │   ├── clefs.py            # Clef at the start of the first staff
│   │   ├── voice_split.py      # Page grouping and splitting of full sets
│   │   ├── voice_drafts.py     # Validation and recovery of review drafts
│   │   ├── voice_assignments.py # Provenance and confirmed part labels
│   │   ├── voice_split_revisions.py # Replacement and rollback of generated PDFs
│   │   └── export_package.py   # ZIP preview, metadata and manifest
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── routes/             # File-based routing (TanStack Router)
│   │   ├── components/         # UI components
│   │   └── lib/                # API client, types, queries
│   └── package.json
└── data/
    ├── instrument_mapping.json # Customizable instrument mappings
    ├── uploads/                # Uploaded PDFs (by project)
    └── exports/                # Processed job results
```

## Processing Pipeline

1. **PDF → Image** — Convert pages at 300 DPI
2. **Rotate & Deskew** — Apply rotation and auto-straighten via Hough line detection
3. **Split** — Optionally divide pages for two-page spreads
4. **Crop & Format** — Percentage-based crop with customizable canvas formatting (A4 Portrait, A4 Landscape, or As cropped)
5. **Enhance** — Dynamic contrast optimization
6. **OCR** — Extract instrument name from the top section of each page; the top quarter also becomes the searchable text layer
7. **Reconstruct** — Embed images into PDF with searchable text layer

## Local voice-analysis benchmark

From `backend/`, run `python benchmark_voices.py /path/to/score.pdf --language English`.
The command prints JSON with the page count, detected parts and groups, unknown
pages, unnumbered continuation pages, possible duplicates and processing time. Page indices are zero-based.

Use `--expected /path/to/reference.json` to count pages requiring a correction.
The reference must assign every page exactly once, using the same labels as the
selected language. A page counts once if its label or its ordered group differs.
Without a reference, the correction count is `null`.

```json
{"groups":[{"instrument":"Clarinet","voice":"2","key":"Bb","pages":[0,1]}]}
```

Keep real score PDFs and their evaluation files outside the repository.

Voice analysis reads the part label from the header and, when the header has
none, from the footer. It uses the PDF text layer when it is readable and local
Tesseract otherwise, also for PDFs whose embedded fonts yield only control codes.
The label may share its line with the work title, a tempo marking or the composer.
Combined parts such as *Horn F I & III*, a key before or after the instrument and
typical OCR errors such as *Flügelhom*, *Posaunein8b*, *ITROMPETE* or a flat read
as *Be* are recognized, as are ordinals (*1st Bb Clarinets*), plurals (*Flutes*,
*Klarinetten*) and joined numbers (*1/2. Horn*); a label in parentheses only names
an alternative part. Words of the work title never name the instrument, so
*Trompeten-Echo* is no trumpet part, and copyright lines such as *Edition Hohner*
are skipped. A page whose header names several instruments on lines of their own
is taken as a conductor score and flagged. Pages are read in parallel, by up to
eight Tesseract processes with one thread each.

Scanned march cards often lie sideways in the PDF. When the staff lines of a
scanned page run vertically, its header is read in both turns and the turn with
more confidently read text wins; pages without a clear result follow the
orientation of most pages in the set. The review shows these pages upright; the PDFs
themselves are not turned.

Pages join the previous part or conductor score as follows:

- A page that carries the next page number and agrees with any explicit page total
  continues the part.
- Many sets head the first page of every part with the work title, composer or
  arranger. These words are recognized because they recur in the headers of many
  pages. A first page needs at least two of them and about 40 % of a typical
  title block, because movement titles such as *Vienna Woods* recur on later
  pages. A page without them continues the previous part if its own label is
  missing, matches, or differs only in the footer; a different label in the
  footer is flagged for review. A different label in the header starts a new
  part, which covers sets that mix parts with and without the title. A first page
  without a readable label takes the label of its continuation and is flagged.
- Without such title words, a page joins only if it has no page number and
  nothing in its header area except short OCR fragments or common performance
  directions such as *a tempo*, *rit.* or *Più mosso*, or if its footer repeats
  the label of the part. On scans this decision only counts words that Tesseract
  read with confidence, so notes, slurs and handwritten marks that OCR turns into
  stray letters do not split a part. Footers of scans are read the same way.

In every case the page must not be blank, must have the format and orientation
of the previous page within 6 % (phone scans of one set differ slightly in size),
and must not follow a part whose numbering is already complete. The split dialog
marks pages that joined a part without a label of their own. Labels whose part
numbers were guessed from OCR errors, labels that contradict each other on one
page, and labels that occur on more than one print are flagged for review.

Sets often contain several printed copies of a part. Groups with the same label
and page count are compared page by page: after aligning the scans, the ink of
each page must lie on the ink of the other. Scans of one print match closely,
pencil marks included, while parts that differ only in their clef do not. The
split dialog shows the copies of a print as one card, such as *3 copies (same
print)* with the pages of the further copies, exports only the first copy by
default and offers to export all of them. Name and fields of the card apply to
every copy, and *Show copies separately* opens one card per copy.

The clef of each part is read from the start of its first staff: a treble clef
reaches well above and below the staff, a bass clef sits in its upper half. The
split dialog fills the clef field with it (*Violinschlüssel* or *Bassschlüssel*),
and leaves it empty for percussion, unusual clefs or pages without a clear staff.
Treble and bass clef versions of one part, such as *Posaune 1* in both, are then
no longer flagged as the same label occurring twice.

The recognized instruments come from the instrument mapping. The saved
`instrument_mapping.json` extends the built-in list: it keeps only new and changed
entries and the built-in instruments that were deleted, matched by their English
name. Instruments and terms added to the built-in list later, such as
*Bassposaune*, therefore also reach a mapping saved earlier, unless that entry was
changed or deleted there. Files saved by older versions, which hold the whole list,
are read as changes to every entry they contain; instruments missing from them are
added from the built-in list.

### Prepare a two-up score

In the **Prepare** step, select the PDF and turn it upright if needed. Select **Top / bottom**
or **Left / right**, drag the line or use the keyboard slider, and optionally
trim the margins. Select **Adjust sheet … only** before changing a single sheet.
For a set of 33 stacked pairs with the last lower half blank, keep **Top only**
on sheet 33. **Result** should show page 65 on that sheet.

Changes are saved automatically. **Split by voices** in the **Parts** step starts the review, and the
processing of unsplit PDFs uses the same layout. **Reset all** restores the original layout. Preparing
a PDF leaves existing voices active until the next successful split.
The layout is stored under `.pdf-preparations/`. No additional input PDF is created.
The in-memory page crops preserve the source text layer and are not redactions.
Generated parts record the zero-based sheet indices and normalized visible
rectangles in `source_regions`. The export job skips the legacy A3 split for
these parts. Its separate margin and output format settings still apply.

### Review and correct a score

Ambiguous pages are flagged for review. Use **Open cases only** to show unresolved
groups and their reasons. Mark a corrected or verified group as reviewed. The
review also distinguishes explicitly labelled covers, conductor scores,
instrument lists and advertisements. Merging a group with its neighbour moves its pages to the
previous visible group selected for export, or the next eligible group if
there is no earlier one. Without a suitable target the group stays in place.
A new part can start at any page of a group, and a group with the same label and length
can join an earlier one as a further copy.

Use **Save draft** to keep the edits while reviewing a large set. Closing the
dialog saves pending changes. Opening the same PDF resumes the draft without
another analysis. Drafts are stored in the project under `.voice-drafts/` and
are valid for the same source PDF and layout. Changing a layout with an existing
draft requires explicit confirmation. A successful split clears the draft.
Wait for the save to finish before leaving the browser. Review one source in
one window at a time. A damaged draft falls back to a fresh analysis.

Each group in the split dialog has fields for instrument, part number, key and
clef. Splitting confirms these fields for the generated PDF. The processing job
then uses the confirmed fields, including intentionally empty ones, and runs no
instrument OCR for that PDF. The job review marks them as confirmed, and you can
still edit them there. A group without an instrument is not confirmed, so the
job suggests one by OCR and marks it for review. The same applies to PDFs that
were uploaded directly or split before this feature. The group name only sets
the generated filename.

Confirmations and split provenance are stored per generated PDF in the project folder under
`.voice-assignments/`, together with the PDF's SHA-256 checksum. They survive
restarts. A confirmation is ignored if the PDF changes, and it is removed when
the PDF is deleted. Changing the job's output language keeps confirmed fields.

Splitting the same original again replaces its active voice PDFs. The previous
PDFs and their sidecars are kept in the project's
`.previous-voice-splits/<original filename>/split-…/` directory. Future export
jobs read only the active PDFs. Completed export jobs keep their existing
results. PDFs from older splits that lack provenance stay in the project and
can be checked manually before export. New assignments record checksums for
both the source and the part. Parts with the checksum of the source are
replaced even after the source was deleted and uploaded again unchanged. If
the source content changes, the previous
parts stay active for manual review. Older records without a source checksum
rely on the original filename, split marker and part checksum. If a part has
itself been split, replacing its parent is blocked to protect its descendants.

To restore a previous split, stop the app. Move the current voices and their
matching `.voice-assignments/<filename>.json` files aside together, then copy
the chosen archived PDFs and their sidecars back to the corresponding paths
in the project. Keep the source PDF in place and start the app again.

## Import pre-sorted ZIP parts

Upload PDFs and ZIPs together with the existing multipart project upload. Use
one project per work. A PDF in an archive represents one part unless you split
it explicitly. Keep the source archive separately. The project holds unchanged
PDFs and checksum-bound origin records in `.zip-sources/`. Archive directory
names are used as evidence only. A colliding basename gets a numeric suffix.

The import stages all files first. Each ZIP can have up to 2,000 entries. The
combined size of uncompressed PDF members per request is limited to 512 MiB.
Only stored and deflated PDF members are supported. Encrypted members, unsafe
paths and invalid PDFs abort the upload. Other file types are skipped.

The job compares PDF subject or keywords, first-page header text, the filename
and the immediate parent folder. Local header OCR can supplement incomplete
scan labels. Automatic review requires two distinct, consistent sources including
PDF metadata, header text or a matching OCR label. A matching filename and
folder alone leave the part open for manual review. Conflicts, single hints
and flagged copies also stay open. Byte-identical imported PDFs are flagged and
remain selected until the reviewer excludes them. The review filter never
changes the ZIP selection. Save the job before leaving to retain the review;
creating the ZIP saves it as well. A job records the digest of every PDF it
reads. When the project changes afterwards, its ZIP dialog lists the added,
removed or changed PDFs. While an export or split runs, deleting PDFs answers
409, as uploading does.

Use **Remember spelling** to add an instrument alias to an existing mapping.
The explicit action applies to future analyses across projects. A duplicate
term for a different instrument is rejected. Edit aliases in the mapping
table. No correction history, additional service or database is required.

## Score package export

**Part list** on the job page downloads the assignments shown there as a CSV
table (UTF-8, semicolons): instrument, part, transposition, clef, page count,
whether the part goes into the ZIP, and the project file.

In the job review, open **Create ZIP**, check the score metadata and
select the parts to include. Preview the destination paths before creating the
ZIP. Sources used for voice splitting stay in the project and are skipped by
subsequent processing jobs. You can include any original PDF as an unchanged
copy at the root of the ZIP alongside `manifest.json`.

The default filename is `{title} - {instrument} {voice}.pdf`. Names are unique
across registers. Transposition and clef can resolve collisions, and any
remaining collision receives a number shown in the preview. Unmapped instruments
use the configurable default register. Each register has one folder, and the
default folder template is `{register}`.

Enter register mappings as `Instrument = Register`, one per line, using the
edited instrument name. A wind band preset fills the mapping with numbered
register folders in score order (*0 Partitur*, *1 Flöte-Oboe*, *2 Klarinette*,
*3 Fagott-Saxophon*, *4 Trompete-Horn*, *5 Tiefes Blech*, *6 Schlagzeug*,
*7 Weitere Instrumente*) and sends unmapped parts to *Sonstige*. Folder names
follow the interface language, and every built-in instrument is listed under its
German and English name. The preset applies while no mapping has been saved, and
a button restores it. Templates and register mapping are saved on the server
in `data/export_settings.json` when the destinations are previewed, so every
browser and device uses the same ones. Settings that older versions kept in a
browser are used there until settings are first saved on the server. *Back up as
file* downloads the settings as a JSON file, and *Load from file* reads such a
file and saves it on the server, for example from another installation. The
downloaded file can also be copied to `data/export_settings.json` as it is.
Filename placeholders are `title`, `composer`, `arranger`, `instrument`,
`register`, `voice`, `key`, `clef`, and `archive_id`. Include the instrument
and either the title or a populated archive ID. Folder templates accept
`register`, `title`, `composer`, `arranger`, and `archive_id`. They describe a
single folder per register.

Title and composer are written to PDF title and author metadata. Arranger and
publisher are stored as XMP metadata. The manifest lists the metadata, each
relative path with the project PDF it came from (`project_file`), and the
optional original's SHA-256 checksum. The server uses this
same manifest to preview paths and build the ZIP.
