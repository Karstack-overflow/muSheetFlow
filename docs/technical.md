# Technical details

How the recognition, the review and the export work, for developers and administrators.
The guide for librarians is [notenwart.md](notenwart.md) (German).

## Page processing

With *As cropped*, full legacy crop and no image operations, the score export keeps
the prepared PDF pages including vectors, colours, annotations and existing text.
Only the preview of the first page is rendered. Image-only scans get no new text
layer in this path. PDF preparation may use a CropBox, which hides content without
erasing it. Only distribute trusted documents. This is not redaction or sanitization.

With image processing enabled, the pipeline is as follows.

1. Render each visible page at 300 DPI. Pages of a split PDF use the layout of the **Prepare** step.
   If chosen, pure black and white scans are cleaned here (see below).
2. Turn and straighten the page.
3. Fit it to the paper of the prepared page (*Automatic*: A3 to A6 in its own orientation), always to A4 or A5 in portrait or landscape, or keep its own size (*As cropped*).
4. Raise the contrast with a common tone curve for all colour channels.
5. Read the instrument from the header of parts nobody has confirmed. The text of the header
   also becomes the searchable text layer.
6. Write the pages as images into a new PDF. The original is never changed.

**Scan cleanup** (`core/scan_cleanup.py`, setting `clean_scans`, off by default) only touches pages
that consist of one 1-bit image. It estimates how dark the paper is around each spot, keeps what is
clearly darker, always keeps staff lines and stems, drops tiny specks that stand alone and smooths
the edges. It uses OpenCV and NumPy only and cleans one page at a time to limit the memory. Pages
where noise covers at least `STAINED` of the paper of pieces are listed in `stained` of the ZIP job, and
the ZIP step shows them before and after (`voice-preview/{page}?cleaned=true`). Dots may be missing on
such pages: in a 1-bit scan they cannot be told from dirt.

Project settings from earlier versions (rotation, A3 split, crop) still apply until they are
removed in the **Prepare** step.

## Voice recognition

Voice analysis reads the part label from the header and, when the header has
none, from the footer. It uses the PDF text layer when it is readable and local
Tesseract otherwise, also for PDFs whose embedded fonts yield only control codes.
The heading is the top 15 % of the page. Where the print starts lower, as on the lower
half of a cut sheet, it reaches down to 6 % of the page height below the first printed line.
The label may share its line with the work title, a tempo marking or the composer.
Combined parts such as *Horn F I & III*, a key before or after the instrument and
typical OCR errors such as *Flügelhom*, *Posaunein8b*, *ITROMPETE*, *IB* for *I B* or a
flat read as *Be* are recognized, as are ordinals (*1st Bb Clarinets*), plurals (*Flutes*,
*Klarinetten*) and joined numbers (*1/2. Horn*); a label in parentheses only names
an alternative part. A number behind a finished label, as in *Trompete 1 in B 2*, is
not read as a part number. Compound names are not cut down to a word they contain: *Bass
Drum* is no tuba, and an *English Horn* stays unread until the mapping has a term for it.
Flexible editions name *1. Stimme in B* or *Begleitung 1, 2 in C* above the instruments
that may play it; these are read as the parts *Stimme* and *Begleitung* when number and
key are given. Some of the test headings follow the test cases of
[DominikBritz/Notenwart](https://github.com/DominikBritz/Notenwart). Words of the work
title never name the instrument, so *Trompeten-Echo* is no trumpet part, and copyright
lines such as *Edition Hohner* are skipped. A page whose header names several
instruments on lines of their own is taken as a conductor score and flagged. Pages are
read in parallel, by up to four Tesseract processes with one thread each. A semaphore shares these slots
across the API process, including both project types and PDF export. Each Tesseract
run has a 60-second timeout. At most two batches of scanned pages wait for header OCR.
The orientation vote retains only text and copies of any required footer strips. Exact
margin matches share OCR results within one analysis. Each page still gets its own
preview, vote and comparison of the printed content.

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
and must not follow a part whose numbering is already complete. Conflicting page totals or a different orientation prevent both numbered and
inferred joins. Overlapping but different part numbers and doubtful labels on
continuations require a check. The review
marks pages that joined a part without a label of their own. Labels whose part
numbers were guessed from OCR errors, labels that contradict each other on one
page, and labels that occur on more than one print are flagged for review. So is a part
without a number when other parts of the instrument in the same key have one, because OCR
loses a small roman numeral more easily than the instrument. Percussion is exempt.

For repeated labels the analysis compares every page, including colour and visible
annotations. Only identical 300 DPI renderings with the same clef form a copy set.
The review then shows one card and selects the first copy by default. **Show copies
separately** opens the individual cards. After alignment, similar scans may still
appear as `same_print` candidates in the benchmark. They stay separate and selected
for review because a small difference can be a changed note or a pencil mark.

The clef of each part is read from the start of its first staff: a treble clef
reaches well above and below the staff, a bass clef sits in its upper half. The
review fills the clef field with it (*Violinschlüssel* or *Bassschlüssel*),
and leaves it empty for percussion, unusual clefs or pages without a clear staff.
Treble and bass clef versions of one part, such as *Posaune 1* in both, are then
no longer flagged as the same label occurring twice.

Explicit flute/piccolo and tenorhorn/baritone pairs on one line become one proposed
assignment when their numbers and keys agree or are complementary. These proposals
always require review. Also check the transposition of an alto horn, bass
flugelhorn or bass trumpet when no clear key was found. The strict single-label parser for ZIP imports is unchanged.
The preset places them in the flute and low brass folders respectively.

The recognized instruments come from the instrument mapping. The saved
`instrument_mapping.json` extends the built-in list: it keeps only new and changed
entries and the built-in instruments that were deleted, matched by their English
name. Instruments and terms added to the built-in list later, such as
*Bassposaune*, therefore also reach a mapping saved earlier, unless that entry was
changed or deleted there. Files saved by older versions, which hold the whole list,
are read as changes to every entry they contain; instruments missing from them are
added from the built-in list.

## Prepared layouts

The **Prepare** step turns, cuts and trims the sheets of a PDF, with exceptions for single
sheets. The voice analysis, the split and the processing of unsplit PDFs use this layout. Preparing
a PDF leaves existing voices active until the next successful split.
The layout is stored under `.pdf-preparations/`. No additional input PDF is created.
The in-memory page crops preserve the source text layer and are not redactions.
Generated parts record the zero-based sheet indices and normalized visible
rectangles in `source_regions`. The export job skips the legacy A3 split for
these parts. Its separate margin and output format settings still apply.

## Review, drafts and splitting

Ambiguous pages are flagged for review. Covers, instrument lists, advertisements and
blank pages are recognized and excluded from the export unless they are selected; conductor
scores are labelled as such. Merging a group with its neighbour moves its pages to the
previous visible group selected for export, or to the next eligible one. Without a suitable
target the group stays in place.

Changes are saved as a draft in the project under `.voice-drafts/`. A draft is valid for the
same source PDF and layout, and changing a layout with an existing draft requires explicit
confirmation. A successful split clears the draft. A damaged draft falls back to a fresh
analysis. There is one draft per source, so review it in one window at a time.

The review queue keeps indices into the original draft. Filtering changes only
the visible queue. Moving pages and merging still use the neighbouring groups in
score order. The preview loads the prepared page and, in comparison mode, one
neighbour, with the same revision and rotation as the analysis. Only parts that
would be exported count towards progress. The ready count includes recognised
parts with no outstanding flags as well as manual confirmations.

The project list exposes `review` for current drafts, with total included parts,
pending parts and a filename to resume. These counts are cached against changes
to the source, layout and draft. Keep the inclusion and open-part conditions in
`_draft_counts` and `isOpenForReview` in sync. The summary is informational.
Saving and splitting still verify the source revision.

Each group in the review has fields for instrument, part number, key and
clef. Before splitting, the UI lists the pages and assignments of any open parts
selected for export and asks for explicit confirmation. Excluded parts and parts
with all pages skipped are omitted. Open or separately edited copies remain visible
when copies are grouped. Confirmation applies only to the current split request.
Splitting confirms these fields for the generated PDF. The processing job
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

## Import of pre-sorted ZIPs

A PDF in an archive represents one part unless you split
it explicitly. Keep the source archive separately. The project holds unchanged
PDFs and checksum-bound origin records in `.zip-sources/`. Archive directory
names are used as evidence only. A colliding basename gets a numeric suffix.

The import stages all files first. Each ZIP can have up to 2,000 entries. The
combined size of individual PDFs and uncompressed PDF members per request is
limited to 512 MiB. The importer counts bytes while staging and accepts PDF
basenames up to 220 UTF-8 bytes. FastAPI parses multipart bodies before staging.
Also limit HTTP request sizes at the proxy and monitor temporary space.
Only stored and deflated PDF members are supported. Encrypted members, unsafe
paths and invalid PDFs abort the upload. Other file types are skipped.

The job compares PDF subject or keywords, first-page header text, the filename
and the immediate parent folder. Local header OCR can supplement incomplete
scan labels. Automatic review requires two distinct, consistent sources including
PDF metadata, header text or a matching OCR label. A matching filename and
folder alone leave the part open for manual review. Conflicts, single hints
and flagged copies also stay open. Byte-identical imported PDFs are flagged and
remain selected until the reviewer excludes them. A job records the digest of every PDF it
reads. When the project changes afterwards, its ZIP dialog lists the added,
removed or changed PDFs. While an export or split runs, deleting PDFs answers
409, as uploading does.

Use **Remember spelling** to add an instrument alias to an existing mapping.
The explicit action applies to future analyses across projects. A duplicate
term for a different instrument is rejected. Edit aliases in the mapping
table. No correction history, additional service or database is required.

## Job history

Reusing a deleted project name marks its retained jobs as `detached` in `job_meta.json` before
creating the new project directory. They stay in the job history, independent of the new project's
files, settings, automatic processing and deletion. The newest job is determined by its timestamp
including the UTC offset and milliseconds. Older timestamps without fractional seconds remain valid.

## ZIP export

Changing an included assignment or selection marks the last ZIP as outdated. The default
download returns 409 until a successful rebuild. History links explicitly request the
previous file with `?previous=true`. The review and ZIP writer take an exclusive job lock.
Automatic cleanup skips busy jobs. Manual deletion checks the locks before removing files.
A reviewed part only propagates to the project if its PDF, layout and previous assignment
still match what the job saw.

When processing finishes, `job_meta.json` records the generated PDF for each project PDF
in `part_files`. Saving a review requires every pair exactly once, including excluded parts.
Only the four assignment fields, `reviewed` and `excluded` can change. The server keeps
the original order and evidence. A mismatched list returns HTTP 409 before any confirmation.
Older jobs without `part_files` can still be reviewed. On the first new run their pages
are rendered again, preserving exclusions for unchanged inputs.

**Part list** in the ZIP step downloads the assignments shown there as a CSV
table (UTF-8, semicolons): instrument, part, transposition, clef, page count,
whether the part goes into the ZIP, and the project file.

Sources used for voice splitting stay in the project and are skipped by
subsequent processing jobs. You can include any original PDF as an unchanged
copy at the root of the ZIP alongside `manifest.json`.

The default filename is `{title} - {instrument} {voice}.pdf`. Names are unique
across registers. Transposition and clef can resolve collisions, and any
remaining collision receives a number shown in the preview. Unmapped instruments
use the configurable default register. Each register has one folder, and the
default folder template is `{register}`.

Choose the folder of each instrument under **Instruments → Folders in the ZIP**.
A folder applies to the German and English name of an instrument, and renaming a
folder moves all its instruments. A wind band preset fills in numbered folders in
score order (*0 Partitur*, *1 Flöte-Oboe*, *2 Klarinette*, *3 Fagott-Saxophon*,
*4 Trompete-Horn*, *5 Tiefes Blech*, *6 Schlagzeug*, *7 Weitere Instrumente*) and
sends all other instruments to *Sonstige*. The preset applies while nothing has
been saved, and a button restores it. Folders and templates are saved on the
server in `data/export_settings.json`, so every browser and device uses the same
ones. Settings that older versions kept in a browser are used there until the
folders are first saved on the server. *Back up as file* downloads the settings
as a JSON file, and *Load from file* reads such a file, for example from another
installation; **Save** then applies it. The downloaded file can also be copied to
`data/export_settings.json` as it is.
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

## One part, many pieces

A project chooses its workflow when it is created: `POST /projects/` accepts `workflow`,
either `parts` (default) or `pieces`. It is kept in `settings.json`. A project without
the field uses `parts`, and saving the settings never changes the choice. In a `pieces`
project loose pieces and books can coexist. The shared `part` setting applies unless a
PDF has an assignment in `.voice-assignments/`.

**Church book**. In Prepare, choose Church book for a PDF with several hymns on a page.
The numbered mode of `analyze-book?numbered=true` skips heading detection and numbers
the prepared pages from 1 in reading order. Explicit preparation cuts still apply.
Handwritten numbers are not read. Edit a number and use **Renumber from here** to
continue from that number, or correct individual pages. Each positive integer up
to 99999 can occur once per book. Reopening the same layout restores the numbers.

The reviewed `numbers` array goes to `split-book` with the page boundaries.
One PDF is created per prepared page. The filename prefix is stored separately
from the editable title in `.piece-details/`. For example, changing the title of
`07 - Kirchenbuch Seite 7.pdf` to `Largo` produces `07 - Largo.pdf`. The usual
collision handling applies across books. Replacing a split preserves manual
titles for identical pages at the same position.

**A4** and **A5** are project-wide output sizes that keep the orientation of each prepared page. The ZIP step also offers one fixed orientation for all pages.
It enables page processing in the pieces workflow. Pages are scaled proportionally
to the paper with white padding, independently of the scan width. Review the
other processing options before export, especially automatic cropping.
`page_scale` (50 to 150, default 100) shrinks or enlarges the music on every fixed or automatic paper
size. An enlargement stops where print, plus a margin of 3 mm, would reach the edge of the page.

**Books** (`core/piece_split.py`). In Prepare, `POST /projects/{p}/files/{f}/analyze-book`
applies the current preparation to an in-memory copy. Horizontal strokes locate staves.
The detector checks the heading area and wide gaps between systems for a new heading,
using the text layer or local OCR. It proposes a start flag and an optional horizontal
cut percentage per prepared page. The first page always starts a piece. The section
below a cut starts another. Each section belongs to exactly one piece in reading order.
If at least two pages have PDF bookmarks, these start pieces and supply titles and numbers. If at
least half of the pages have one, a page without a bookmark continues the piece before it unless
its title differs. The other titles come from one quick reading and are only labels for the review.

The boundaries are kept in `.book-drafts/<file>.pieces.json` (`numbered.json` for church books),
bound to the preparation revision. `PUT /projects/{p}/files/{f}/book-draft` saves the changes of the
user. `analyze-book` returns the draft, then the last accepted split, and otherwise analyzes the
book; `fresh=true` always analyzes it. A new preparation, a split and deleting the file remove the draft.

`POST /projects/{p}/files/{f}/split-book` accepts the reviewed pages and source revision.
It validates coverage and the revision before replacing the split. The existing split
lock, staging area and source markers protect the originals. The source marker stores the reviewed
boundaries for the same preparation revision. The project keeps generated PDFs with
their source regions. Crop boxes hide the rest of each scan, so this is not
redaction. Collection metadata stays on the book. Unchanged pieces with the same name,
bytes and provenance keep their corrections. Replaced PDFs and their sidecars move to
`.previous-voice-splits/`. Review, recognition and ZIP creation all exclude split sources.

**Recognition** (`core/header_lines.py`, `core/title_recognition.py`) reads the first page as
it is prepared. It uses the text layer above the first staff if there is one, otherwise two
local Tesseract readings with different page segmentation. Lines are cut at wide gaps, and
spaced letters are joined. The title is the line with the best score of size, central
position, confidence and plausible words, after instruments, tempo markings, publishers,
numbers and dedications are left out. Names are taken from stated roles ("Musik:",
"Komp.", "von", "by", "Arr.", "Bearb.", "Text:"), otherwise from the top right. PDF metadata
confirms or questions what is on the page. Names of programs, scanners and files are ignored,
and an author that is not on the page never becomes the composer.

Each field is `sure`, `unsure` or `empty`, with reason codes that the frontend translates.
Only what both OCR readings agree on can be `sure`, unless the metadata confirms it. That is
a rule, not a measured probability.

Results are stored in `.piece-details/<file>.json`, bound to the SHA-256 of the PDF. What the
user enters is kept apart from the suggestion, so reading a page again after a new preparation
never replaces it. `POST /projects/{p}/pieces/recognition` reads new or changed PDFs in the
background, `GET /projects/{p}/pieces` returns the review list, and `PUT
/projects/{p}/files/{f}/piece` saves entries.

**Checks** (`core/piece_checks.py`) run whenever the details are read, so they also apply to pieces
recognized earlier and nothing about them is stored. A title that nearly matches words of the file
name, for example without its umlauts, becomes `unsure` and offers the other spelling. The same
happens to a composer or arranger that nearly matches a name already entered or confirmed in any
`pieces` project. The names are collected from `.piece-details/`; there is no separate list. An
empty title offers the file name unless it looks like a scanner's. A check never fills, replaces
or confirms a field. `GET /projects/{p}/pieces` returns the names as `names`,
and the review offers them while typing.

**Numbers and lists** (`core/piece_list.py`). Every piece can have a number such as `7` or `2-3`,
stored with its details. `POST /projects/{p}/pieces/list-text` returns the text of an uploaded PDF or
text file without storing it. `POST /projects/{p}/pieces/list` compares a table of contents with
titles and file names and returns the matches, the missing entries and the PDFs that are not
listed. It changes nothing. `PUT /projects/{p}/pieces` saves the matches the user accepted.
The list is kept as `piece_list` in the project settings. `POST /projects/{p}/files/{f}/find-titles`
looks for given titles on all prepared pages (`core/title_search.py`), using the text layer or sparse
local OCR, and returns the pages. Book analysis uses the list too: the first page on which a listed
title stands starts a piece there, or gets a cut above the title.

**Export** (`core/piece_export.py`): `POST /projects/{p}/pieces/export` makes a flat ZIP with
one PDF per piece. By default the pages are only cut and turned as prepared; with
`process_pages` they go through the page processing described above. File names are
`{title}.pdf`; equal names get the instrument and part, then a number. A piece without a title
keeps the name of its PDF. Title and composer are written as PDF title and author, the arranger
as XMP metadata (`msf:arranger`), because PDF has no common field for it. Empty fields clear
leftovers such as the name of a scanner. A number becomes a prefix with at least two digits.
With the project setting `number_pieces` the position in the book replaces these numbers in the file names. With
`combined_pdf` the ZIP also gets one PDF with all pieces and a bookmark for each.

## Local voice-analysis benchmark

From `backend/`, run `python benchmark_voices.py /path/to/score.pdf --language English`.
The command prints JSON with the page count, detected parts and groups, unknown
pages, unnumbered continuation pages, possible duplicates and processing time. Page indices are zero-based.

Use `--expected /path/to/reference.json` to count pages requiring a correction.
The reference must assign every page exactly once, using the same labels as the
selected language. A page counts once if its label or its ordered group differs.
The optional `clef` field is checked only where the reference supplies it.
Without a reference, the correction count is `null`. It counts affected pages,
not clicks. `review_group_count` and `review_pages` describe the initial open
cases in the split review, including inferred continuations and excluding
unselected extras. A flag can accompany a perfectly correct suggestion.

For a reproducible Linux load test, run the following in `backend/` with the
test dependencies and four OCR languages installed. Use a fresh process for
each size. Point `PYTHONPATH` at another checkout's backend to compare revisions.

```bash
export DATA_DIR="$(mktemp -d)" OMP_THREAD_LIMIT=1
for n in 50 100 200 300; do
  PYTHONPATH=. python tests/benchmark_scale.py "$n"
done
```

The synthetic set repeats 25 two-page parts (scanned header, digital continuation).
Exact repeats exercise reuse and duplicate checks. The JSON reports elapsed
analysis time with thumbnails, CPU seconds with child processes, peak Python
RSS in MiB, groups, candidate copies, groups with any review reason (including
copies), page differences from the known instrument, number, key and grouping,
and time for planning and writing the ZIP of all reference parts with a CRC check
afterwards. This excludes page enhancement and is not an accuracy estimate for
unrelated scans.

```json
{"groups":[{"instrument":"Clarinet","voice":"2","key":"Bb","pages":[0,1]}]}
```

Keep real score PDFs and their evaluation files outside the repository.

## Local container check

With Python 3.12+ and Docker Compose 2.24.4+ on Linux, build a local image and check
the production service without starting a second service or using live data.

```bash
docker build -t musheetflow:check .
MUSHEETFLOW_IMAGE=musheetflow:check python3 e2e/compose_smoke.py
```

The check uses a private temporary directory, an ephemeral loopback port and
UID 10001. It exercises the API and frontend probe, the four Tesseract languages,
a clean stop and restoring the test data directory with a saved preference and a synthetic PDF. Test a backup of your installation separately.


## Checking the ZIP contents

The register tree uses the paths and source identifiers from the export preview.
The response also reports `renamed_sources` for collisions resolved by the server
and the optional original's page count. Both are display hints outside the manifest.
Filtering the tree never edits the selection or the payload bound to the preview ID.
Part previews read the processed job files. The original, if included, uses the
unprepared source. The separate workflow for a folder of pieces previews project
pages before any optional final image processing.
