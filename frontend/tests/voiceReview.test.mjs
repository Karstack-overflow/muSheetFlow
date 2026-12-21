import assert from "node:assert/strict";
import test from "node:test";
import { matchingOptions, needsReview, removeVoiceGroup } from "../src/lib/voiceReview.ts";

const group = (page) => ({ pages: [{ page }], reviewed: true });
const visible = () => false;

test("removing a part after an excluded cover moves its pages to the next included part", () => {
  const cover = { ...group(0), excluded: true };
  const parts = [cover, group(1), group(2)];
  const [first, target] = removeVoiceGroup(parts, 1, visible);
  assert.deepEqual(first, { ...group(0), excluded: true });
  assert.deepEqual(target.pages, [{ page: 1 }, { page: 2 }]);
  assert.equal(target.review, true);
  assert.equal(target.reviewed, false);
  assert.deepEqual(parts[2].pages, [{ page: 2 }]);
});

test("prefer an earlier included part, skipping hidden copies and excluded groups", () => {
  const copy = group(1);
  const excluded = { ...group(2), excluded: true };
  const parts = [group(0), copy, excluded, group(3), group(4)];
  const result = removeVoiceGroup(parts, 3, (part) => part === copy);
  assert.deepEqual(result.map((part) => part.pages.map((p) => p.page)), [[0, 3], [1], [2], [4]]);
});

test("keep pages for manual assignment when there is no eligible target", () => {
  const parts = [{ ...group(0), excluded: true }, group(1)];
  assert.equal(removeVoiceGroup(parts, 1, visible), null);
  assert.equal(removeVoiceGroup([group(0)], 0, visible), null);
  assert.deepEqual(removeVoiceGroup([...parts, { pages: [] }], 2, visible), parts);
});

function importedPart(...origins) {
  return {
    instrument: "Klarinette",
    assignment_source: origins[0],
    evidence: origins.map((origin) => ({ origin, label: "Klarinette" })),
  };
}

test("matching filename and folder stay open until manually reviewed", () => {
  const part = importedPart("filename", "folder");
  assert.equal(needsReview(part), true);
  assert.equal(needsReview({ ...part, reviewed: true }), false);
  assert.equal(needsReview({ ...part, excluded: true }), false);
});

test("automatic review needs distinct sources including a PDF hint", () => {
  assert.equal(needsReview(importedPart("text", "filename")), false);
  assert.equal(needsReview(importedPart("metadata", "folder")), false);
  assert.equal(needsReview(importedPart("folder", "ocr")), false);
  assert.equal(needsReview(importedPart("text", "text")), true);
  assert.equal(needsReview(importedPart("metadata")), true);
  assert.equal(needsReview(importedPart("ocr")), true);
});

test("conflicts, copies and reopened suggestions remain open", () => {
  const part = importedPart("text", "filename");
  assert.equal(needsReview({ ...part, assignment_source: "conflict" }), true);
  assert.equal(needsReview({ ...part, duplicate_of: "First.pdf" }), true);
  assert.equal(needsReview({ ...part, reviewed: false }), true);
  assert.equal(needsReview({ instrument: "Horn", assignment_source: "confirmed" }), false);
});

test("typing part of a name offers the closest instrument first", () => {
  const options = ["Bassposaune", "Posaune", "Tuba"];
  assert.deepEqual(matchingOptions(options, "posau"), ["Posaune", "Bassposaune"]);
  assert.deepEqual(matchingOptions(options, " "), options);
  assert.deepEqual(matchingOptions(options, "Alphorn"), []);
});
