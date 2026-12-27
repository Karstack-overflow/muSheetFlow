# Librarian workflows

Run the optional browser checks on Linux after installing the normal backend and
frontend development dependencies. The Python interpreter running the script also
needs PyMuPDF and Playwright. Use an isolated test environment.

```sh
(cd frontend && npm ci && npm run build)
python -m pip install playwright
python -m playwright install chromium
python e2e/workflows.py
```

Set `CHROMIUM_PATH` or `BACKEND_PYTHON` for an existing browser or a separate
backend environment. Local Tesseract needs English, German, Italian and French.
The script starts its own FastAPI process on loopback port 18345, using temporary
storage and generated PDFs. It refuses to use an occupied port. It checks draft
resume, both confirmation choices, ordered page counts, filenames, original bytes
and metadata in the register ZIP. The second project checks title corrections
with the keyboard and vector pages in the flat ZIP. No external service is needed.
