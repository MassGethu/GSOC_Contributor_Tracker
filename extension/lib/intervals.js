// JS port of core/intervals.py (E3). Same rules, same constants, same test vectors:
// test/intervals.test.js runs every case in core/test_vectors.json, the file the
// Python tests use too. Change the Python first, then port the change here.
//
// Times are milliseconds since the epoch (UTC). Parse ISO strings with parseTs(),
// which rejects timestamps without a timezone, like Python's aware-datetime check.

export const GAP = 5 * 60 * 1000;
export const TAIL = 2 * 60 * 1000;
export const MAX_INTERVAL = 60 * 60 * 1000;
export const DAY_TIMEZONE = "Asia/Kolkata";

const ZONED = /(Z|[+-]\d{2}:?\d{2})$/i;

export function parseTs(text) {
  if (typeof text !== "string" || !ZONED.test(text)) {
    throw new RangeError(`timestamps must include a timezone: ${text}`);
  }
  const ms = Date.parse(text);
  if (Number.isNaN(ms)) throw new RangeError(`not a timestamp: ${text}`);
  return ms;
}

export function toIso(ms) {
  return new Date(ms).toISOString().replace(/\.\d{3}Z$/, "Z");
}

function checkInterval([start, end]) {
  if (!Number.isFinite(start) || !Number.isFinite(end)) {
    throw new RangeError("interval bounds must be timestamps");
  }
  if (end <= start) throw new RangeError(`interval end ${end} is not after start ${start}`);
}

/** Merge overlapping or touching intervals. Input order doesn't matter. */
export function union(intervals) {
  intervals.forEach(checkInterval);
  const sorted = [...intervals].sort((a, b) => a[0] - b[0] || a[1] - b[1]);
  const merged = [];
  for (const [start, end] of sorted) {
    const last = merged[merged.length - 1];
    if (last && start <= last[1]) {
      if (end > last[1]) last[1] = end;
    } else {
      merged.push([start, end]);
    }
  }
  return merged;
}

/** Events no more than `gap` apart form one block: [first, last + tail]. */
export function sessionize(events, gap = GAP, tail = TAIL) {
  events.forEach((t) => {
    if (!Number.isFinite(t)) throw new RangeError("events must be timestamps");
  });
  const ts = [...events].sort((a, b) => a - b);
  if (ts.length === 0) return [];
  const blocks = [];
  let start = ts[0];
  let prev = ts[0];
  for (const t of ts.slice(1)) {
    if (t - prev <= gap) {
      prev = t;
      continue;
    }
    blocks.push([start, prev + tail]);
    start = prev = t;
  }
  blocks.push([start, prev + tail]);
  return union(blocks); // tails can make adjacent blocks touch
}

/** Cut intervals into pieces no longer than `maxLen` (the API's limit). */
export function splitLong(intervals, maxLen = MAX_INTERVAL) {
  const out = [];
  for (const interval of intervals) {
    checkInterval(interval);
    let [start, end] = interval;
    while (end - start > maxLen) {
      out.push([start, start + maxLen]);
      start += maxLen;
    }
    out.push([start, end]);
  }
  return out;
}

/** Total milliseconds after de-duplication. */
export function total(intervals) {
  return union(intervals).reduce((sum, [s, e]) => sum + (e - s), 0);
}

// IST has no daylight saving, so a fixed +05:30 offset is exact.
const IST_OFFSET = (5 * 60 + 30) * 60 * 1000;
const DAY = 24 * 60 * 60 * 1000;

function istDate(ms) {
  return new Date(ms + IST_OFFSET).toISOString().slice(0, 10);
}

/** Deduplicated milliseconds per IST calendar day ("YYYY-MM-DD"), split at midnight. */
export function dailyTotals(intervals) {
  const days = {};
  for (const [start, end] of union(intervals)) {
    let cur = start;
    while (cur < end) {
      const nextMidnight = Math.floor((cur + IST_OFFSET) / DAY) * DAY + DAY - IST_OFFSET;
      const pieceEnd = Math.min(end, nextMidnight);
      const day = istDate(cur);
      days[day] = (days[day] || 0) + (pieceEnd - cur);
      cur = pieceEnd;
    }
  }
  return days;
}
