import assert from "node:assert/strict";
import test from "node:test";
import { groupFilesBySource, looksLikeSet } from "../src/lib/projectFiles.ts";

const file = (filename, source) => ({ filename, source });
const order = (files) => groupFilesBySource(files).map(({ file, nested }) => [file.filename, nested]);

test("lists parts below the score they were made from", () => {
  assert.deepEqual(order([file("A.pdf"), file("B.pdf"), file("B_Horn.pdf", "B.pdf"), file("A_Oboe.pdf", "A.pdf")]),
    [["A.pdf", false], ["A_Oboe.pdf", true], ["B.pdf", false], ["B_Horn.pdf", true]]);
});

test("keeps parts of a deleted score and of parts split again", () => {
  assert.deepEqual(order([file("X_Horn.pdf", "X.pdf"), file("A.pdf"), file("A_1.pdf", "A.pdf"), file("A_1_a.pdf", "A_1.pdf")]),
    [["X_Horn.pdf", false], ["A.pdf", false], ["A_1.pdf", true], ["A_1_a.pdf", true]]);
});

test("lists the parts in the order of the score", () => {
  const part = (filename, source_pages) => ({ filename, source: "A.pdf", source_pages });
  assert.deepEqual(order([part("Horn.pdf", [9]), part("Flute.pdf", [2, 1]), part("Old.pdf"), file("A.pdf")]),
    [["A.pdf", false], ["Flute.pdf", true], ["Horn.pdf", true], ["Old.pdf", true]]);
});

test("an unsplit PDF with many pages is probably a full set", () => {
  assert.equal(looksLikeSet({ filename: "Set.pdf", page_count: 20 }), true);
  assert.equal(looksLikeSet({ filename: "Horn.pdf", page_count: 2 }), false);
  assert.equal(looksLikeSet({ filename: "Set.pdf", page_count: 20, split_source: true }), false);
  assert.equal(looksLikeSet({ filename: "Score.pdf", page_count: 20, assignment: { instrument: "Partitur" } }), false);
});
