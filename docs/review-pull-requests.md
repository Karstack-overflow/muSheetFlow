# Pull request drafts for the production review

These are local drafts. The base is `Karstack-overflow/muSheetFlow` at `eef1489`.
Target the fork's `master` for independent changes. For stacked branches use the
indicated parent until it lands, then check the diff against the updated base.
The aggregate `qa/production-review` replays the commits for cross-feature checks.
Avoid submitting the aggregate alongside individual PRs.

Run Python test commands from `backend/` with an isolated `DATA_DIR`, Tesseract
and all four languages. Frontend commands run from `frontend/`. Both end-to-end
scripts run from the repository root. Tests use synthetic inputs.

## 1. Keep similar prints selected until reviewed

Branch `fix/verify-printed-copies`

A shifted scan can look almost identical even when one note or one pencil mark
differs. Compare every page at 300 DPI in RGB with visible annotations and require
the same clef before grouping copies. Near matches remain separate candidates.
An exact copy of a second version joins that version. The job preview shows annotations.

Run `python -m pytest -q tests/test_part_layouts.py`. Check the changed note,
annotation, exact third copy and multi-page examples. Existing drafts retain their
selection. Review older drafts separately.

## 2. Require a deliberate decision for unresolved parts

Branch `fix/open-voice-review`

Splitting writes assignments to the project. Show included open groups and their
pages before that happens. Allow returning to review or explicitly accepting the
suggestions in one step. Leave missing instruments unconfirmed. Keep independently
edited copies accessible and avoid an extra prompt when everything is resolved.

Run `npm test`, `npm run lint` and `npx tsc -b`. Exercise both actions in the
dialog and resume an edited draft. Check German and English labels.

## 3. Preserve the link between reviewed parts and processed PDFs

Branch `fix/review-result-integrity`

Reject incomplete reviews, repeated entries and mismatched file pairs before
writing confirmations. Keep the original result order and recognition evidence
on the server. Persist an independent file map for new jobs. Rebuild legacy
cached pages once if the map is missing. Avoid reusing symbolic links.

Run `python -m pytest -q tests/test_automatic_processing.py tests/test_job_persistence.py`.
Verify that a rejected save leaves the previous review intact.

## 4. Retire obsolete ZIP downloads and protect in-flight exports

Branch `fix/stale-zip-review` depends on `fix/review-result-integrity`.

Mark a previous ZIP as outdated when a saved label or inclusion changes. Keep
the previous file explicitly available in job history until a successful rebuild.
Protect newer project assignments from an older review and serialize saves,
language changes, ZIP generation and deletion. Skip busy jobs during cleanup.

Run `python -m pytest -q tests/test_automatic_processing.py tests/test_project_deletion.py`
and `npm test`. Verify the stale state after a restart, the explicit previous download,
the rebuilt ZIP, and deletion attempts while the writer holds the lock.

## 5. Separate retained jobs from a new project with the same name

Branch `fix/active-project-jobs`

Detach historical jobs before reusing a deleted project name. Prevent old
jobs from inheriting new files, settings or processing state. Keep downloads
available. Select the most recent active job consistently and guard workflow
changes. This cannot identify all name collisions that predate the change.

Run `python -m pytest -q tests/test_automatic_processing.py tests/test_pieces.py`
and `npm test`. Delete a project while retaining jobs and recreate it in each mode.

## 6. Check continuation evidence before joining pages

Branch `fix/voice-boundaries`

Reject joins across conflicting page totals or page formats. Flag doubtful
continuation labels and sets of part numbers that overlap without agreeing.
Keep the existing inference for plausible unlabelled continuations.

Run `python -m pytest -q tests/test_part_layouts.py tests/test_unnumbered_continuations.py`.
Check changed paper orientation and partially overlapping Roman numerals.

## 7. Recognize additional wind and percussion labels conservatively

Branch `feat/wind-part-labels`

Extend multilingual instrument defaults and register suggestions. Suggest
explicit flute/piccolo and tenorhorn/baritone doublings as one reviewed part.
Keep conflicting numbers or keys unresolved. Request a check when the new
transposing brass labels have no readable key. Preserve the strict single-part
parser for evidence from folder names.

Run `python -m pytest -q tests/test_part_labels.py tests/test_voice_analysis.py`
and `npm test`. Check both languages, conflicting doublings and a missing key.

## 8. Bound OCR concurrency and release scan images earlier

Branch `perf/bound-scan-memory`

Limit outstanding scan work and Tesseract calls within the application process.
Share readings only across identical header and footer inputs within one analysis.
Keep only the footer data still needed after the header pass. Leave every page
available for grouping. No persistent cache or extra service is required.

Run `python -m pytest -q tests/test_part_layouts.py tests/test_voice_analysis.py tests/test_title_recognition.py`.
Use the independent scale harness in PR 11 to compare CPU time, memory and
assignment differences. Evaluate unique scans separately from repeated pages.

## 9. Preserve colour markings and avoid rasterizing untouched pages

Branch `fix/pdf-fidelity`

Use a common contrast curve on colour channels. With *As cropped* and all image
operations off, keep the prepared PDF content, text and annotations and render
only the preview. Invalidate older page-render caches. Existing image-only scans
do not gain an OCR text layer in the pass-through path. A crop is not redaction.

Run `python -m pytest -q tests/test_page_colors.py tests/test_processor.py tests/test_pdf_preparation.py`.
Check annotation colour, fine lines, page order, metadata, legacy crops and original bytes.

## 10. Apply one staging budget to PDFs and ZIP members

Branch `fix/import-budget`

Count actual bytes for directly uploaded files and archive members in one
512 MiB request budget. Validate basename length, stage before publication and
move blocking import work out of the event loop. HTTP body limits still belong
at the proxy because multipart parsing happens before staging.

Run `python -m pytest -q tests/test_score_import.py tests/test_project_files.py`.
Cover both input orders, exact budget, encrypted PDFs and rejected batches.

## 11. Separate benchmark review flags from assignment differences

Branch `test/score-benchmarks`

Count initial open review groups using the selection rules of the UI. Compare
clefs when supplied by the reference. Add a Linux benchmark that generates
50 to 300 synthetic mixed pages and verifies the ZIP entry count, uniqueness
and CRCs. Keep performance testing opt-in.

Run `python -m pytest -q tests/test_benchmark_voices.py` and
`PYTHONPATH=. python tests/benchmark_scale.py 50`. Follow the technical guide
for larger runs.

## 12. Exercise both librarian workflows in Chromium

Branch `test/librarian-workflows` depends on `fix/open-voice-review`.

Drive the built application against a temporary backend. Cover importing,
correcting a part, resuming a draft, both confirmation choices, register paths,
original bytes and ZIP contents. Also edit titles with the keyboard and verify
the flat ZIP and vector content in the pieces workflow. Playwright is optional.

Build the frontend and run `python e2e/workflows.py` as described in `e2e/README.md`.

## 13. Keep manual ARM64 builds off the rolling distribution tag

Branch `fix/arm64-test-tags`

Generate the rolling ARM64 tag only for the default branch. Smoke-test a tag
actually produced by the metadata action and push only this run's generated tags.
Preserve commit-specific tags and bounded retries.

Validate YAML, shell syntax and the tag loop with a stub push command. On an
authorized PR inspect the native smoke job with publishing disabled. No registry
write is needed to review this change.

## 14. Check Compose readiness and document non-root operation and recovery

Branch `chore/compose-health`

Check both the API and built frontend, allow a graceful stop and enable
no-new-privileges. Default to loopback. LAN installations must set
`MUSHEETFLOW_BIND` before updating. Document an explicit non-root UID/GID
and existing mount permissions. The image user is unchanged unless configured.

Run both Compose configuration checks. Build a local image and run
`MUSHEETFLOW_IMAGE=musheetflow:check python3 e2e/compose_smoke.py` on Linux.
Verify UID 10001, all four OCR languages, health, a clean stop and recovery of a
synthetic PDF and settings. Do not mount production data.
