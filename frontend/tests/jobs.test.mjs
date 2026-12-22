import assert from "node:assert/strict";
import test from "node:test";
import { newestByProject, newestFirst, processingRequest, settingsChanged } from "../src/lib/jobs.ts";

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
