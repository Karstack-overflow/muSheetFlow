import assert from "node:assert/strict";
import test from "node:test";
import { cutPosition, regions, setRule, sheetNumbers, wholePage } from "../src/lib/pdfPreparation.ts";

const horizontal = { ...wholePage, direction: "horizontal" };

test("number the prepared pages, including a final single half", () => {
  const plan = { standard: horizontal, exceptions: { 32: { ...horizontal, keep: "first" } } };
  assert.deepEqual(sheetNumbers(plan, 33, 32), { first: 65, total: 65 });
  assert.deepEqual(sheetNumbers(plan, 33, 1), { first: 3, total: 65 });
});

test("editing a sheet override and the standard independently preserves the other settings", () => {
  const original = { standard: horizontal, exceptions: { 1: horizontal } };
  const one = setRule(original, 1, wholePage);
  const many = setRule(one, 2, { ...horizontal, position: 44 });
  assert.equal(many.standard.position, 44);
  assert.deepEqual(many.exceptions[1], wholePage);
  assert.deepEqual(sheetNumbers(many, 3, 2), { first: 4, total: 5 });
  assert.deepEqual(original.exceptions[1], horizontal);
});

test("compute both preview regions inside trimmed margins in reading order", () => {
  const margins = { left: 10, right: 5, top: 15, bottom: 5 };
  assert.deepEqual(regions({ ...horizontal, position: 25, margins }).parts, [
    { top: 15, left: 10, width: 85, height: 20 },
    { top: 35, left: 10, width: 85, height: 60 },
  ]);
  assert.deepEqual(regions({ ...wholePage, direction: "vertical", keep: "second", margins }).parts, [
    { top: 15, left: 52.5, width: 42.5, height: 80 },
  ]);
  assert.deepEqual(regions({ ...wholePage, margins }).parts, [{ top: 15, left: 10, width: 85, height: 80 }]);
});

test("dragging outside the preview stays in range and matches the keyboard slider step", () => {
  assert.equal(cutPosition(-0.07), 5);
  assert.equal(cutPosition(1.3), 95);
  assert.equal(cutPosition(0.543), 54.5);
});
