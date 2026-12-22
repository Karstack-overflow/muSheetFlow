import type { FileInfo } from "./types";

const firstPage = ({ source_pages: pages }: FileInfo) => (pages?.length ? Math.min(...pages) : Infinity);
const inScoreOrder = (a: FileInfo, b: FileInfo) =>
  firstPage(a) === firstPage(b) ? a.filename.localeCompare(b.filename) : firstPage(a) - firstPage(b);

/** More pages than a single part usually has, and nobody said which part it is: probably a full set. */
export function looksLikeSet(file: FileInfo) {
  return !file.split_source && !file.source && !file.assignment && (file.page_count ?? 0) > 4;
}

/** Files in reading order: every split score is followed by the parts made from it. */
export function groupFilesBySource(files: FileInfo[]): { file: FileInfo; nested: boolean }[] {
  const names = new Set(files.map((file) => file.filename));
  const isPart = (file: FileInfo) => !!file.source && file.source !== file.filename && names.has(file.source);
  const listed = new Set<string>();
  const list = (file: FileInfo, nested: boolean): { file: FileInfo; nested: boolean }[] => {
    if (listed.has(file.filename)) return [];
    listed.add(file.filename);
    return [{ file, nested }, ...files.filter((part) => isPart(part) && part.source === file.filename).sort(inScoreOrder)
      .flatMap((part) => list(part, true))];
  };
  return files.filter((file) => !isPart(file)).flatMap((file) => list(file, false));
}

/** The other PDFs that usually need the same preparation: the parts of the same score, or all PDFs not made from one. */
export function preparedTogether(files: FileInfo[], file: FileInfo): FileInfo[] {
  return files.filter((other) => other.filename !== file.filename && !other.split_source
    && (other.source ?? null) === (file.source ?? null));
}
