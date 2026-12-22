import type { FileInfo } from "./types";

/** Files in reading order: every split score is followed by the parts made from it. */
export function groupFilesBySource(files: FileInfo[]): { file: FileInfo; nested: boolean }[] {
  const names = new Set(files.map((file) => file.filename));
  const isPart = (file: FileInfo) => !!file.source && file.source !== file.filename && names.has(file.source);
  const listed = new Set<string>();
  const list = (file: FileInfo, nested: boolean): { file: FileInfo; nested: boolean }[] => {
    if (listed.has(file.filename)) return [];
    listed.add(file.filename);
    return [{ file, nested }, ...files.filter((part) => isPart(part) && part.source === file.filename)
      .flatMap((part) => list(part, true))];
  };
  return files.filter((file) => !isPart(file)).flatMap((file) => list(file, false));
}
