import assert from "node:assert/strict";
import test from "node:test";
import { cutPosition, finishedFormats, maxMargin, moveFrame, outputRatio, pageScale, paperFormats, regions, rotateRule, ruleForSheet, setRule, sheetFormat, sheetNumbers, wholePage } from "../src/lib/pdfPreparation.ts";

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

test("paper formats cut a larger sheet around the centre of the frame", () => {
  const a4 = [595, 842];
  assert.deepEqual(paperFormats(wholePage, a4).map(({ name, orientation }) => `${name} ${orientation}`),
    ["a5 portrait", "a5 landscape", "a6 portrait", "a6 landscape"]);
  const [a5] = paperFormats(wholePage, a4);
  assert.deepEqual([a5.margins, a5.active], [{ left: 15, right: 14.5, top: 15, bottom: 14.5 }, false]);
  const moved = { ...wholePage, margins: { left: 0, right: 29.5, top: 0, bottom: 29.5 } };
  assert.deepEqual([paperFormats(moved, a4)[0].margins, paperFormats(moved, a4)[0].active], [moved.margins, true]);
  // The formats refer to the sheet as it is turned: half of a landscape A3 sheet is A4 portrait.
  const [a4Portrait] = paperFormats({ ...wholePage, rotation: 90 }, [842, 1191]);
  assert.deepEqual([a4Portrait.name, a4Portrait.orientation, a4Portrait.margins],
    ["a4", "portrait", { left: 25, right: 25, top: 0, bottom: 0 }]);
});

test("a scan slightly narrower than A4 still offers A5 landscape", () => {
  const names = (size) => paperFormats(wholePage, size).map(({ name, orientation }) => `${name} ${orientation}`);
  const scan = [572.56, 772.58]; // 202 mm wide
  assert.deepEqual(names(scan), ["a5 portrait", "a5 landscape", "a6 portrait", "a6 landscape"]);
  const a5 = paperFormats(wholePage, scan)[1];
  assert.deepEqual([a5.margins.left, a5.margins.right], [0, 0]);
  const cut = { ...wholePage, margins: a5.margins };
  assert.equal(paperFormats(cut, scan)[1].active, true);
  assert.deepEqual(finishedFormats(cut, scan), [{ name: "a5", orientation: "landscape" }]);
  assert.ok(!names([420, 595]).some((name) => name.startsWith("a5"))); // The sheet itself is A5.
});

test("the result has the shape of the exported page", () => {
  assert.equal(outputRatio("As cropped", 595, 300), undefined);
  assert.equal(outputRatio("Automatic", 595, 421), 210 / 148);
  assert.equal(outputRatio("Automatic", 842, 1191), 297 / 420);
  assert.equal(outputRatio("A5", 842, 595), 210 / 148);
  assert.equal(outputRatio("A5", 595, 842), 148 / 210);
  assert.equal(outputRatio("A5 Landscape", 595, 842), 210 / 148);
  assert.equal(outputRatio("A5 Portrait", 842, 595), 148 / 210);
  assert.equal(outputRatio("A4 Portrait", 842, 595), 210 / 297);
});

test("the whole sheet is upright or landscape as it is turned", () => {
  assert.deepEqual(sheetFormat(wholePage, [595, 842]), { name: "a4", orientation: "portrait" });
  assert.deepEqual(sheetFormat({ ...wholePage, rotation: 90 }, [595, 842]), { name: "a4", orientation: "landscape" });
});

test("the finished page follows the cut", () => {
  const formats = (rule, size) => finishedFormats(rule, size).map(({ name, orientation }) => `${name} ${orientation}`);
  assert.deepEqual(formats(wholePage, [842, 1191]), ["a3 portrait"]);
  assert.deepEqual(formats({ ...wholePage, direction: "vertical" }, [1191, 842]), ["a4 portrait"]);
  assert.deepEqual(formats({ ...wholePage, rotation: 90, direction: "vertical" }, [842, 1191]), ["a4 portrait"]);
  assert.deepEqual(formats(horizontal, [595, 842]), ["a5 landscape"]);
  assert.deepEqual(formats({ ...horizontal, landscape_only: true }, [595, 842]), ["a4 portrait"]);
  assert.deepEqual(formats({ ...wholePage, margins: { left: 5, right: 5, top: 5, bottom: 5 } }, [595, 842]), ["a4 portrait"]);
  assert.deepEqual(formats(wholePage, [2480, 3508]), ["a4 portrait"]); // A scan without a real size.
});

test("moving the frame keeps its size and stays on the sheet", () => {
  const rule = { ...wholePage, margins: { left: 10, right: 20, top: 0, bottom: 40 } };
  assert.deepEqual(moveFrame(rule, 5.2, 10), { left: 15, right: 15, top: 10, bottom: 30 });
  assert.deepEqual(moveFrame(rule, -50, 90), { left: 0, right: 30, top: 40, bottom: 0 });
  assert.equal(maxMargin(rule, "top"), 50);
});

test("notes grow on the page only as far as their print fits", () => {
  const a4 = 210 / 297;
  const centred = { left: 0.2, right: 0.8, top: 0.2, bottom: 0.8 };
  assert.equal(pageScale(70, a4, a4, centred), 0.7);
  assert.equal(pageScale(130, a4, a4, centred), 1.3);
  assert.equal(pageScale(150, a4, a4, { ...centred, left: 0.1 }), 1.25);
  assert.equal(pageScale(150, a4, a4, { left: 0, right: 1, top: 0, bottom: 1 }), 1);
  assert.equal(pageScale(150, a4, a4), 1);
  // Half as wide as the paper, so there is room at the sides.
  assert.equal(pageScale(150, a4, a4 / 2, { left: 0, right: 1, top: 0.2, bottom: 0.8 }), 1.5);
});
