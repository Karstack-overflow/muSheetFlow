import assert from "node:assert/strict";
import test from "node:test";
import {
  copyTargets, groupsForSplit, isExported, isHiddenCopy, isOpenForReview, joinAsCopy, keptPages, matchingOptions,
  needsReview, removeVoiceGroup, reviewQueue, splitVoiceGroup, toReviewGroups, toggleSkipped, sameNamed,
} from "../src/lib/voiceReview.ts";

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
  assert.deepEqual(matchingOptions(["Jiří Vzorek"], "jiri"), ["Jiří Vzorek"]);
});

const clarinet = (pages, more = {}) => ({
  name: "Klarinette 3", assignment: { instrument: "Klarinette", voice: "3", key: "Bb", clef: "" },
  pages: pages.map((page) => ({ page })), reviewReasons: ["same_label_different_prints"], ...more,
});

test("open parts need explicit approval, while reviewed and clear assignments go straight to split", () => {
  const checked = clarinet([0], { reviewed: true });
  const clear = clarinet([1], { reviewReasons: [] });
  const excluded = clarinet([2], { excluded: true });
  const skipped = clarinet([3], { pages: [{ page: 3, skipped: true }] });
  const groups = [checked, excluded, clear, skipped];
  assert.deepEqual(groupsForSplit(groups), [checked, clear]);
  const open = clarinet([4]);
  assert.equal(groupsForSplit([...groups, open]), null);
  assert.deepEqual(groupsForSplit([...groups, open], true), [checked, clear, open]);
  assert.equal(open.reviewed, undefined);
  assert.equal(groupsForSplit([{ ...clear, review: true }]), null);
});

test("unassigned parts stay unconfirmed even when a draft marked them reviewed", () => {
  for (const instrument of ["", " ", "Unknown", "unknown_instrument"]) {
    const part = clarinet([0], { assignment: { ...clarinet([]).assignment, instrument }, reviewed: true });
    assert.equal(groupsForSplit([part]), null);
    assert.deepEqual(groupsForSplit([part], true), [part]);
    assert.equal(isOpenForReview(part), true);
  }
});

test("an open or separately corrected copy cannot hide behind an already reviewed part", () => {
  const first = clarinet([0], { copySet: 0, copy: { number: 1, count: 2 }, reviewed: true });
  const copy = clarinet([1], { copySet: 0, copy: { number: 2, count: 2 } });
  const hidden = (group) => isHiddenCopy(group, [first, group], new Set());
  assert.equal(hidden(copy), false);
  assert.equal(groupsForSplit([first, copy]), null);
  assert.equal(hidden({ ...copy, excluded: true }), true);
  assert.equal(hidden({ ...copy, reviewed: true }), true);
  assert.equal(hidden({ ...copy, reviewed: true, assignment: { ...copy.assignment, voice: "2" } }), false);
  assert.equal(isHiddenCopy({ ...copy, reviewed: true }, [first, copy], new Set([0])), false);
});

test("a new part starts at the chosen page, right after its group", () => {
  const parts = [clarinet([0, 1, 2], { reviewed: true }), clarinet([3])];
  const result = splitVoiceGroup(parts, 0, 1);
  assert.deepEqual(result.map((part) => part.pages.map((p) => p.page)), [[0], [1, 2], [3]]);
  assert.equal(result[0].reviewed, false);
  assert.equal(result[1].reviewed, undefined);
  assert.equal(result[1].review, true);
  // Two copies in one group: split them, then join the second as a copy.
  assert.deepEqual(copyTargets(splitVoiceGroup([clarinet([0, 1])], 0, 1), 1), [0]);
});

test("a missed copy joins an existing set and follows its export choice", () => {
  const parts = [
    clarinet([0, 1], { copySet: 0, copy: { number: 1, count: 2 }, reviewed: true }),
    clarinet([2, 3], { copySet: 0, copy: { number: 2, count: 2 }, excluded: true }),
    clarinet([4, 5]),
  ];
  assert.deepEqual(copyTargets(parts, 2), [0]);
  const result = joinAsCopy(parts, 2, 0);
  assert.deepEqual(result.map((part) => part.copy), [1, 2, 3].map((number) => ({ number, count: 3 })));
  assert.deepEqual(result.map((part) => !!part.excluded), [false, true, true]);
  assert.deepEqual(result.map((part) => part.reviewReasons), [[], [], []]);
});

test("two sets merge, while another print of the label stays flagged", () => {
  const parts = [
    clarinet([0]), clarinet([1], { copySet: 1, copy: { number: 1, count: 2 } }),
    clarinet([2], { copySet: 1, copy: { number: 2, count: 2 } }), clarinet([3]),
  ];
  const result = joinAsCopy(parts, 1, 0);
  assert.deepEqual(result.map((part) => part.copy?.number), [1, 2, 3, undefined]);
  assert.equal(new Set(result.slice(0, 3).map((part) => part.copySet)).size, 1);
  assert.equal(result[3], parts[3]);
  assert.equal(result[0].reviewReasons.length, 1);
});

test("parts that differ in label, length or clef are no copies", () => {
  const bass = clarinet([5], { assignment: { ...clarinet([]).assignment, clef: "Bassschlüssel" } });
  const treble = clarinet([6], { assignment: { ...clarinet([]).assignment, clef: "Violinschlüssel" } });
  assert.deepEqual(copyTargets([clarinet([0, 1]), bass, treble], 2), []);
});

test("a page left out stays in its group but not in the PDF", () => {
  const parts = [clarinet([0, 1]), clarinet([2, 3]), clarinet([4])];
  const result = toggleSkipped(parts, 0, 1, new Set([0, 1, 2]));
  // Hidden copies follow, unless their pages no longer correspond.
  assert.deepEqual(result.map((part) => keptPages(part).map((p) => p.page)), [[0], [2], [4]]);
  assert.deepEqual(result.map((part) => part.pages.length), [2, 2, 1]);
  assert.deepEqual(keptPages(toggleSkipped(result, 0, 1, new Set())[0]).map((p) => p.page), [0, 1]);

  const [none] = toggleSkipped(result, 0, 0, new Set());
  assert.equal(isExported(none), false);
  assert.equal(isOpenForReview(none), false);
});

test("a joined copy leaves out the same pages", () => {
  const [first, copy] = joinAsCopy(toggleSkipped([clarinet([0, 1]), clarinet([2, 3])], 0, 0, new Set()), 1, 0);
  assert.deepEqual([first, copy].map((part) => keptPages(part).map((p) => p.page)), [[1], [3]]);
});

test("covers and blank pages are not exported, unknown parts start without an instrument", () => {
  const found = (kind) => ({ kind, name: "X", instrument: "Unknown_Instrument", voice: "", key: "", raw_ocr: [], thumbnails: [], turns: [], pages: [0] });
  const [cover, blank, part] = toReviewGroups([found("cover"), found("blank"), found("part")]);
  assert.deepEqual([cover, blank, part].map(isExported), [false, false, true]);
  assert.equal(part.assignment.instrument, "");
});

test("the queue starts on an open part, wraps and stays usable after the last confirmation", () => {
  const part = (page, review = false) => ({
    ...group(page), review, reviewed: false, assignment: { instrument: "Horn" },
  });
  const groups = [part(0), part(1, true), { ...part(2, true), excluded: true }, part(3, true)];
  const queue = (index, filter = false) => reviewQueue(groups, new Set(), index, filter);
  assert.equal(queue(-1).active, 1);
  assert.equal(queue(1).next, 3);
  assert.equal(queue(3).next, 1);
  assert.deepEqual(queue(0, true).rows, [1, 3]);
  groups[1].reviewed = true;
  assert.equal(queue(1, true).active, 3);
  assert.equal(queue(3).next, undefined);
  groups[3].reviewed = true;
  assert.equal(queue(3, true).filtered, false);
  assert.deepEqual(queue(3, true).rows, [0, 1, 2, 3]);
  assert.equal(reviewQueue([], new Set(), 5, true).active, -1);
});

test("hidden copies never take focus and independent open copies can be reviewed", () => {
  const parts = [1, 2].map((number) => ({
    ...group(number), name: "Horn", copy: { number, count: 2 }, copySet: 0,
    assignment: { instrument: "Horn", voice: "", key: "" },
  }));
  assert.deepEqual(reviewQueue(parts, new Set(), 1, false).rows, [0]);
  assert.deepEqual(reviewQueue(parts, new Set([0]), 1, false).rows, [0, 1]);
  parts[1].reviewed = false;
  parts[1].review = true;
  assert.equal(reviewQueue(parts, new Set(), 0, true).active, 1);
});

test("parts of the same name are found, but not copies, other clefs or excluded parts", () => {
  const part = (voice, more = {}) => ({
    name: voice, pages: [{ page: 0 }], assignment: { instrument: "Trompete", voice, key: "", clef: "Violinschlüssel" }, ...more,
  });
  const [first, second, other] = [part("1"), part("1"), part("2")];
  const bass = part("2", { assignment: { ...other.assignment, clef: "Bassschlüssel" } });
  const copies = [part("3", { copySet: 1 }), part("3", { copySet: 1 })];
  const found = sameNamed([first, second, other, bass, ...copies, part("2", { excluded: true })]);
  assert.deepEqual([...found.keys()], [first, second]);
  assert.deepEqual(found.get(first), [second]);
});
