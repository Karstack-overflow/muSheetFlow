import assert from "node:assert/strict";
import test from "node:test";
import { latestJob, newestFirst } from "../src/lib/jobs.ts";

const old = { id: "old" };
const older = { id: "older" };
const first = { id: "first", created_at: "2026-12-22T10:00:00+01:00" };
const second = { id: "second", created_at: "2026-12-22T09:30:00+00:00" };

test("dated jobs come first, the newest at the top", () => {
  assert.deepEqual(newestFirst([old, first, second]).map(({ id }) => id), ["second", "first", "old"]);
});

test("links to the newest job only when it is known", () => {
  assert.equal(latestJob([]), undefined);
  assert.equal(latestJob([old]), old);
  assert.equal(latestJob([old, older]), undefined);
  assert.equal(latestJob([old, first, second]), second);
});
