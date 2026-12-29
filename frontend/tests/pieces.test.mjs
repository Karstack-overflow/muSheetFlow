import assert from "node:assert/strict";
import test from "node:test";
import { isOpen, namesForUpload, pieceRank, sortPieces } from "../src/lib/pieces.ts";

const field = (status, value = status === "empty" ? "" : "X") => ({ value, status, reasons: [], alternative: "", suggested: value });
const piece = (filename, title, composer = "sure", arranger = "sure") =>
  ({ filename, title: field(title), composer: field(composer), arranger: field(arranger) });

test("shows uncertain and empty fields first", () => {
  const pieces = [
    piece("confirmed.pdf", "confirmed", "confirmed", "confirmed"), piece("sure.pdf", "sure"),
    piece("no arranger.pdf", "sure", "sure", "empty"), piece("composer.pdf", "sure", "unsure"),
    piece("title.pdf", "unsure"), piece("2 no title.pdf", "empty"), piece("10 no title.pdf", "empty"),
  ];
  const ranks = Object.fromEntries(pieces.map((item) => [item.filename, pieceRank(item)]));
  assert.deepEqual(sortPieces([...pieces, piece("reading.pdf", "empty")], ranks).map(({ filename }) => filename), [
    "2 no title.pdf", "10 no title.pdf", "title.pdf", "composer.pdf", "no arranger.pdf", "sure.pdf", "confirmed.pdf", "reading.pdf",
  ]);
  assert.deepEqual(pieces.map((item) => isOpen(pieceRank(item))), [false, false, false, true, true, true, true]);
});

test("a confirmed empty composer is done, a confirmed empty title is not", () => {
  const done = piece("a.pdf", "confirmed", "confirmed", "confirmed");
  assert.equal(isOpen(pieceRank({ ...done, composer: field("confirmed", "") })), false);
  assert.equal(isOpen(pieceRank({ ...done, title: field("confirmed", "") })), true);
});

test("numbered pieces follow their number, not their file name", () => {
  const pieces = [
    piece("a.pdf", "sure"), { ...piece("b.pdf", "sure"), number: "10" }, { ...piece("c.pdf", "sure"), number: "2-3" },
  ];
  assert.deepEqual(sortPieces(pieces, { "a.pdf": 4, "b.pdf": 4, "c.pdf": 4 }).map(({ filename }) => filename), ["c.pdf", "b.pdf", "a.pdf"]);
  const page = { ...piece("page.pdf", "confirmed", "confirmed", "confirmed"), title: field("confirmed", ""), number: "7" };
  assert.equal(isOpen(pieceRank(page)), false);
});

test("keeps equal names from subfolders apart and skips PDFs already in the project", () => {
  assert.deepEqual(namesForUpload(["Lied.pdf", "Marsch.pdf", "lied.pdf", "Lied (2).pdf", "Alt.pdf"], ["alt.pdf"]),
    ["Lied.pdf", "Marsch.pdf", "lied (3).pdf", "Lied (2).pdf", null]);
});
