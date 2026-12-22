import type { JobResult } from "./types";

// Excel in German locales reads semicolons as columns and needs the BOM for umlauts.
const SEPARATOR = ";";
const BOM = "\uFEFF";

function cell(value: string | number | undefined) {
  // Names come from scans and file names; a spreadsheet must not run them as formulas.
  const text = String(value ?? "").replace(/^(?=[=+\-@\t\r])/, "'");
  return /[";\r\n]/.test(text) ? `"${text.replaceAll('"', '""')}"` : text;
}

/** One row per part with its instrument, part number, transposition and clef. */
export function partListCsv(results: JobResult[], header: string[], yes: string, no: string) {
  const rows = results.map((part) => [
    part.instrument, part.voice, part.key, part.clef, part.page_count, part.excluded ? no : yes, part.original_filename,
  ]);
  return BOM + [header, ...rows].map((row) => row.map(cell).join(SEPARATOR)).join("\r\n") + "\r\n";
}
