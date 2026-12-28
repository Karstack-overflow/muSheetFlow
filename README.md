# muSheetFlow

Turns scanned sheet music of a wind band into a sorted set of parts: upload the scan, split it
by voices, check what was not clearly recognized and download a ZIP with one folder per register.
Everything runs on your own server. There is no database and no external service.

- [Anleitung für Notenwarte](docs/notenwart.md) (German)
- [Technical details](docs/technical.md)

## Features

- **Split full sets**: finds the parts of a scan with instrument, part number, key and clef, and groups their pages
- **Short review**: only unclear parts are open; drafts are saved automatically
- **Prepare scans**: turn, cut two-page sheets and trim margins, with exceptions for single sheets
- **Printed copies**: recognizes further copies of the same print and exports one of them
- **Pre-sorted parts**: accepts single PDFs and ZIPs
- **ZIP by register**: folders and filenames as you like, with a `manifest.json`; the part list is also available as CSV
- **One part, many pieces** splits books into pieces or keeps whole pages with editable page numbers in [Church book mode](docs/technical.md#one-part-many-pieces). Choose A5 landscape in Prepare or ZIP for uniform print sizes.
- **Originals stay unchanged**: all results are new PDFs with a searchable header

## About this fork

This project builds on [3engel/muSheetFlow](https://github.com/3engel/muSheetFlow) and is
developed independently. Thanks to 3engel for the foundation. This version focuses on wind
bands and their librarians, and also ships a native ARM64 image. Its version numbers start at
2.0.0 and are separate from the original project's. Like the original, it is licensed under
the [GPL-3.0](LICENSE).

Built with FastAPI, PyMuPDF, Tesseract and OpenCV, and with React, TypeScript, TanStack and Tailwind CSS.

## Getting Started

### Prerequisites

- Docker & Docker Compose **or**
- Linux with Python 3.15 + Node.js 22 + Tesseract OCR (`apt install tesseract-ocr tesseract-ocr-deu tesseract-ocr-eng tesseract-ocr-ita tesseract-ocr-fra`)

### Run with Docker (production)

The app ships as a single image: FastAPI serves the API under `/api` and the built frontend.

The CI builds this image after the tests pass and publishes it to the GitHub
Container Registry of the repository: `latest` for every push to `master`, and
`1.2.0` and `1.2` for a tag `v1.2.0`. Pull requests only check that it builds.

The production service listens on the host loopback interface by default. **There is
no login.** For remote access, put an authenticating reverse proxy in front of the
entire site (including `/api`), use TLS, restrict clients and limit HTTP request
sizes. Only set `MUSHEETFLOW_BIND` to a host LAN address on a trusted network
with a suitable firewall. Existing LAN installations must set it before updating.

On a new Linux installation using rootful Docker, run the following as a dedicated
non-root account. Keep `MUSHEETFLOW_USER` in the Compose `.env` for later updates.

```bash
mkdir -p data
printf 'MUSHEETFLOW_USER=%s:%s\n' "$(id -u)" "$(id -g)" >> .env
```

With the variable unset, the image user is retained (currently root). Back up
existing mounts before migrating ownership of **all** data, including hidden files.
Check UID mapping separately for rootless Docker, Docker Desktop and LXC. The
container needs write access to `/app/data`. Use the same mount for every update.

```bash
docker compose -f docker-compose.prod.yml pull     # ghcr.io/karstack-overflow/musheetflow:latest
docker compose -f docker-compose.prod.yml up -d --wait
docker compose -f docker-compose.prod.yml ps
```

- App: http://localhost:3000
- Update after a [backup](docs/notenwart.md#sicherung-und-wiederherstellung-mit-docker-compose). Run the same commands with the same mount.
- Another image, such as a version tag or another fork: set
  `MUSHEETFLOW_IMAGE=ghcr.io/<owner>/musheetflow:<tag>` in a `.env` file next to
  the compose file.
- Build locally instead: `./docker-build.sh` (same name, or `MUSHEETFLOW_IMAGE`).

GitHub publishes a new package as private. Either make it public under the
package settings (*Packages → musheetflow → Package settings → Change visibility*),
or log in on the server first with a token that may read packages:
`docker login ghcr.io -u <github user>`.

### Docker on ARM64

Use `sha-<short-commit>` on AMD64 and `arm64-<short-commit>` on ARM64 to
select a tested build. Pin a digest for immutable deployments. Manually publishing
a feature build on ARM64 updates only its commit tag. The rolling tag follows
the default branch.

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
the voice on the same source and split again. Open the ZIP step. Check the ZIP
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
│   │   ├── processor.py        # Straighten, format and enhance pages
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
