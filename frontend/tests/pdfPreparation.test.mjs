import assert from "node:assert/strict";
import test from "node:test";
import { cutPosition, regions, rotateRule, ruleForSheet, setRule, sheetNumbers, wholePage } from "../src/lib/pdfPreparation.ts";

const upright = (count) => Array(count).fill([300, 400]);
const horizontal = { ...wholePage, direction: "horizontal" };

test("number the prepared pages, including a final single half", () => {
  const plan = { standard: horizontal, exceptions: { 32: { ...horizontal, keep: "first" } } };
  assert.deepEqual(sheetNumbers(plan, upright(33), 32), { first: 65, total: 65 });
  assert.deepEqual(sheetNumbers(plan, upright(33), 1), { first: 3, total: 65 });
});

test("editing a sheet override and the standard independently preserves the other settings", () => {
  const original = { standard: horizontal, exceptions: { 1: horizontal } };
  const one = setRule(original, 1, wholePage);
  const many = setRule(one, 2, { ...horizontal, position: 44 });
  assert.equal(many.standard.position, 44);
  assert.deepEqual(many.exceptions[1], wholePage);
  assert.deepEqual(sheetNumbers(many, upright(3), 2), { first: 4, total: 5 });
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

test("turning a sheet turns its margins and four turns restore the rule", () => {
  const rule = { ...wholePage, margins: { top: 1, right: 2, bottom: 3, left: 4 } };
  const turned = rotateRule(rule, true);
  assert.equal(turned.rotation, 90);
  assert.deepEqual(turned.margins, { top: 4, right: 1, bottom: 2, left: 3 });
  assert.deepEqual(rotateRule(turned, false), rule);
});

test("a cut for landscape sheets leaves upright sheets whole", () => {
  const rule = { ...wholePage, direction: "vertical", keep: "first", landscape_only: true };
  assert.equal(ruleForSheet(rule, [400, 300]).direction, "vertical");
  assert.equal(ruleForSheet(rule, [300, 400]).direction, "none");
  assert.equal(ruleForSheet({ ...rule, rotation: 90 }, [300, 400]).direction, "vertical");
  const plan = { standard: { ...rule, keep: "both" }, exceptions: {} };
  assert.deepEqual(sheetNumbers(plan, [[400, 300], [300, 400]], 1), { first: 3, total: 3 });
});
