import type { Piece, PieceField } from "./types";

export const PIECE_FIELDS = ["title", "composer", "arranger"] as const;

/** What to look at first: a missing title, an uncertain title, other uncertain fields, other empty fields. */
export function pieceRank(piece: Piece) {
  const status = (field: PieceField) => piece[field].status;
  // A numbered page with several pieces needs no title of its own.
  if (status("title") === "empty" || (status("title") === "confirmed" && !piece.title.value && !piece.number)) return 0;
  if (status("title") === "unsure") return 1;
  if (PIECE_FIELDS.some((field) => status(field) === "unsure")) return 2;
  if (PIECE_FIELDS.some((field) => status(field) === "empty")) return 3;
  return PIECE_FIELDS.every((field) => status(field) === "confirmed") ? 5 : 4;
}

/** The title is missing, or something was read that may be wrong. Many pieces simply name no arranger. */
export const isOpen = (rank: number) => rank < 3;

/** Something that is written into the ZIP may be wrong. */
export const isUncertain = (piece: Piece) => PIECE_FIELDS.some((field) => piece[field].status === "unsure");

/** By rank, then by number, then by file name. Pieces that are still being read come last. */
export function sortPieces(pieces: Piece[], ranks: Record<string, number>) {
  const rank = ({ filename }: Piece) => ranks[filename] ?? 9;
  // Without a number after those with one.
  const byNumber = (a: Piece, b: Piece) => Number(!a.number) - Number(!b.number)
    || (a.number ?? "").localeCompare(b.number ?? "", undefined, { numeric: true });
  return [...pieces].sort((a, b) => rank(a) - rank(b) || byNumber(a, b) || a.filename.localeCompare(b.filename, undefined, { numeric: true }));
}

/**
 * Names for the PDFs of a folder. PDFs already in the project are left out, and equal names from
 * different subfolders get a number, because the project keeps all PDFs side by side.
 */
export function namesForUpload(names: string[], existing: string[]) {
  const key = (name: string) => name.normalize("NFC").toLowerCase();
  const present = new Set(existing.map(key));
  const used = new Set([...present, ...names.map(key)]);
  const seen = new Set<string>();
  return names.map((name) => {
    if (present.has(key(name))) return null;
    if (!seen.has(key(name))) {
      seen.add(key(name));
      return name;
    }
    const [, stem, extension] = /^(.*?)(\.[^.]*)?$/.exec(name)!;
    let number = 2;
    while (used.has(key(`${stem} (${number})${extension ?? ""}`))) number += 1;
    const renamed = `${stem} (${number})${extension ?? ""}`;
    used.add(key(renamed));
    return renamed;
  });
}
