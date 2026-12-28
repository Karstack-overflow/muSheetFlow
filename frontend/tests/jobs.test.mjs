import assert from "node:assert/strict";
import test from "node:test";
import { newestByProject, newestFirst, processingRequest, settingsChanged, zipOutdated, zipUrl } from "../src/lib/jobs.ts";

const old = { id: "old" };
const first = { id: "first", created_at: "2026-12-22T10:00:00+01:00" };
const second = { id: "second", created_at: "2026-12-22T09:30:00+00:00" };

test("dated jobs come first, the newest at the top", () => {
  assert.deepEqual(newestFirst([old, first, second]).map(({ id }) => id), ["second", "first", "old"]);
});

test("a project shows its newest job", () => {
  const jobs = [old, first, second].map((job) => ({ ...job, project: job === second ? "Suite" : "March" }));
  assert.deepEqual([...newestByProject(jobs)].map(([project, { id }]) => [project, id]), [["Suite", "second"], ["March", "first"]]);
});

test("kept jobs remain in the history but never become results of a new project", () => {
  const active = { ...first, project: "Suite" };
  const kept = { ...second, project: "Suite", detached: true };
  assert.deepEqual(newestFirst([active, kept]), [kept, active]);
  assert.equal(newestByProject([active, kept]).get("Suite"), active);
  assert.equal(newestByProject([kept]).size, 0);
});

test("pages are outdated only after a setting that changes them", () => {
  const settings = {
    rotation: 0, do_split: false, crop_x: 0, crop_y: 0, crop_w: 100, crop_h: 100, target_language: "Deutsch",
    output_format: "A4 Portrait", jpeg_quality: 75, tab: "settings", title: "Suite",
  };
  const { target_language, ...page_settings } = processingRequest(settings);
  const job = { target_language, page_settings: { ...page_settings, rendering: 1 } };
  assert.equal(settingsChanged(job, { ...settings, tab: "parts", title: "Other" }), false);
  assert.equal(settingsChanged(job, { ...settings, crop_w: 90 }), true);
  assert.equal(settingsChanged(job, { ...settings, jpeg_quality: 80 }), true);
  assert.equal(settingsChanged(job, { ...settings, target_language: "English" }), true);
  // Jobs of older versions did not record how they drew their pages.
  assert.equal(settingsChanged({ target_language }, { ...settings, jpeg_quality: 80 }), false);
});

test("a ZIP is outdated when details or the look of its pages changed", () => {
  const settings = { rotation: 0, do_split: false, crop_x: 0, crop_y: 0, crop_w: 100, crop_h: 100, target_language: "Deutsch",
    auto_deskew: true, auto_enhance: true, remove_white_pages: false, auto_tight_crop: false, jpeg_quality: 75,
    output_format: "Automatic", process_pages: false };
  const page_settings = { crop: { x: 0, y: 0, width: 100, height: 100 }, jpeg_quality: 75, process_pages: false };
  const job = { target_language: "Deutsch", state: "a", page_settings };
  assert.equal(zipOutdated(job, settings, "a"), false);
  assert.equal(zipOutdated(job, settings, "b"), true);
  assert.equal(zipOutdated(job, { ...settings, jpeg_quality: 50 }, "a"), false);
  assert.equal(zipOutdated(job, { ...settings, process_pages: true }, "a"), true);
  const drawn = { ...job, page_settings: { ...page_settings, process_pages: true } };
  assert.equal(zipOutdated(drawn, { ...settings, process_pages: true, jpeg_quality: 50 }, "a"), true);
  assert.equal(zipOutdated(job, { ...settings, combined_pdf: true }, "a"), true);
  // ZIPs made before the clean-up existed do not mention it.
  assert.equal(zipOutdated(drawn, { ...settings, process_pages: true, clean_scans: false }, "a"), false);
  assert.equal(zipOutdated(drawn, { ...settings, process_pages: true, clean_scans: true }, "a"), true);
});

test("only an explicitly outdated ZIP uses the previous version download", () => {
  assert.equal(zipUrl(first), "/api/jobs/first/download");
  assert.equal(zipUrl({ ...first, zip_outdated: true }), "/api/jobs/first/download?previous=true");
});
