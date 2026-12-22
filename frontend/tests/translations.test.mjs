import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const keys = (node, path = "") => Object.entries(node).flatMap(([key, value]) =>
  typeof value === "object" ? keys(value, `${path}${key}.`) : [path + key]);
const read = (language) => JSON.parse(readFileSync(new URL(`../src/i18n/${language}.json`, import.meta.url)));

test("German and English offer the same texts", () => {
  assert.deepEqual(keys(read("de")).sort(), keys(read("en")).sort());
});
