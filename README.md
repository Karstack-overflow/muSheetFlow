# muSheetFlow

A full-stack application for processing and organizing music sheet documents. It helps musicians and orchestras upload PDF sheet music, extract instrument information via OCR, apply transformations, and export standardized results.

## Features

- **Project-based PDF management** — Upload and organize sheet music into projects
- **OCR instrument extraction** — Automatically detect instrument names from sheet headers (English, German, Italian)
- **Page transformations** — Rotation, splitting (left/right pages), cropping, deskewing, formatting, and contrast enhancement
- **Instrument mapping** — Standardize multilingual instrument names with key and voice detection
- **Voice splitting** — Review page groups and create separate PDFs that retain the source PDF's embedded title and author when available
- **Overlay generation** — Visual comparison of multiple score versions
- **Export pipeline** — Generate enhanced PDFs with searchable text layers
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
- Python 3.x + Node.js 18+ + Tesseract OCR (`apt install tesseract-ocr tesseract-ocr-deu tesseract-ocr-ita tesseract-ocr-fra`)

### Native installation on Debian 13

An optional installation for an unprivileged Proxmox LXC uses the built frontend,
a Python virtual environment and systemd. See the [Debian 13 installation guide](deploy/native/README.md)
for installation, updates from the GitHub fork, backup and recovery.

### Run with Docker (production)

The app ships as a single image: FastAPI serves the API under `/api` and the built frontend.

```bash
./docker-build.sh                                # build ghcr.io/3engel/musheetflow:latest
docker compose -f docker-compose.prod.yml up -d
```

- App: http://localhost:3000

### Run with Podman Quadlet (server)

Create `~/.config/containers/systemd/musheetflow.container` (rootful: `/etc/containers/systemd/`):

```ini
[Unit]
Description=muSheetFlow
Wants=network-online.target
After=network-online.target

[Container]
Image=ghcr.io/3engel/musheetflow:latest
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
npm install
npm run dev
```

Or start both at once:

```bash
cd frontend && npm run start-all
```

### Backend Tests

Install `backend/requirements.txt`, then run the tests from `backend/`:

```bash
python -m unittest discover -s tests -v
```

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
│   │   └── mapping.py          # Instrument name standardization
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
6. **OCR** — Extract instrument name from the top section of each page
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

Voice analysis uses the PDF header text when available and falls back to local
Tesseract for image-based pages. A continuation without an instrument heading
joins the previous part or conductor score in two cases. In the first, it carries
the next page number and agrees with any explicit page total. In the second, it
has no page number and nothing in its header area except short OCR fragments or
common performance directions such as *a tempo*, *rit.* or *Più mosso*. The page
must also not be blank, must have the same format as the previous page, and must
not follow a part whose numbering is already complete. The split dialog marks
these unnumbered continuations on each page. A work title, a composer name or any
other header text keeps the page separate for review, because it may be a new
part whose instrument name was not recognized.
Ambiguous pages and visually identical groups are flagged for review. The
review also distinguishes explicitly labelled covers, conductor scores,
instrument lists and advertisements.

Each group in the split dialog has fields for instrument, part number, key and
clef. Splitting confirms these fields for the generated PDF. The processing job
then uses the confirmed fields, including intentionally empty ones, and runs no
instrument OCR for that PDF. The job review marks them as confirmed, and you can
still edit them there. A group without an instrument is not confirmed, so the
job suggests one by OCR and marks it for review. The same applies to PDFs that
were uploaded directly or split before this feature. The group name only sets
the generated filename.

Confirmations are stored per generated PDF in the project folder under
`.voice-assignments/`, together with the PDF's SHA-256 checksum. They survive
restarts. A confirmation is ignored if the PDF changes, and it is removed when
the PDF is deleted. Changing the job's output language keeps confirmed fields.

## Score package export

In the job review, open **Prepare ZIP export**, check the score metadata and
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
edited instrument name. Template preferences are saved in the current browser.
Filename placeholders are `title`, `composer`, `arranger`, `instrument`,
`register`, `voice`, `key`, `clef`, and `archive_id`. Include the instrument
and either the title or a populated archive ID. Folder templates accept
`register`, `title`, `composer`, `arranger`, and `archive_id`. They describe a
single folder per register.

Title and composer are written to PDF title and author metadata. Arranger and
publisher are stored as XMP metadata. The manifest lists the metadata, each
relative path and the optional original's SHA-256 checksum. The server uses this
same manifest to preview paths and build the ZIP.
