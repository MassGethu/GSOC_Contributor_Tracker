// Runs every case in core/test_vectors.json against the JS port (E3).
// node --test   (from extension/)
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import {
  DAY_TIMEZONE, GAP, MAX_INTERVAL, TAIL,
  dailyTotals, parseTs, sessionize, splitLong, toIso, total, union,
} from "../lib/intervals.js";

const vectors = JSON.parse(
  readFileSync(new URL("../../core/test_vectors.json", import.meta.url), "utf8"));

const pairs = (items) => items.map(([s, e]) => [parseTs(s), parseTs(e)]);
const isoPairs = (items) => items.map(([s, e]) => [toIso(s), toIso(e)]);
const normal = (items) => isoPairs(pairs(items));

function cases(group, run) {
  for (const c of vectors[group]) {
    test(`${group}: ${c.name}`, () => {
      if (c.error) assert.throws(() => run(c), RangeError);
      else run(c, true);
    });
  }
}

test("constants match core/intervals.py", () => {
  const c = vectors.constants;
  assert.equal(GAP, c.gap_seconds * 1000);
  assert.equal(TAIL, c.tail_seconds * 1000);
  assert.equal(MAX_INTERVAL, c.max_interval_seconds * 1000);
  assert.equal(DAY_TIMEZONE, c.day_timezone);
});

cases("sessionize", (c, check) => {
  const got = sessionize(c.events.map(parseTs));
  if (check) assert.deepEqual(isoPairs(got), normal(c.expected));
});

cases("union", (c, check) => {
  const got = union(pairs(c.intervals));
  if (check) assert.deepEqual(isoPairs(got), normal(c.expected));
});

cases("total", (c, check) => {
  const got = total(pairs(c.intervals));
  if (check) assert.equal(got, c.expected_seconds * 1000);
});

cases("split_long", (c, check) => {
  const got = splitLong(pairs(c.intervals));
  if (check) assert.deepEqual(isoPairs(got), normal(c.expected));
});

cases("daily_totals", (c, check) => {
  const got = dailyTotals(pairs(c.intervals));
  if (check) {
    const want = Object.fromEntries(
      Object.entries(c.expected).map(([day, seconds]) => [day, seconds * 1000]));
    assert.deepEqual(got, want);
  }
});
