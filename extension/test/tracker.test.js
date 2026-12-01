import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { test } from "node:test";

import { isChatSite, parseChatUrl } from "../lib/chat.js";
import { addTick, buildPayloads, prune, tickTarget, todaySummary, trackedSince } from "../lib/tracker.js";

const MIN = 60 * 1000;
const T0 = Date.parse("2026-12-02T10:00:00Z");
const TAGS = { "chatgpt:abc12345-6789": { repo: "learningequality/kolibri", taggedAt: T0 } };
const CHAT = "https://chatgpt.com/c/abc12345-6789";

// --- URLs ------------------------------------------------------------------------------

test("chat URLs on all three sites are recognised", () => {
  assert.deepEqual(parseChatUrl(CHAT), {
    source: "chatgpt", chatId: "abc12345-6789", key: "chatgpt:abc12345-6789" });
  assert.equal(parseChatUrl("https://chatgpt.com/g/g-p-xyz/c/abc12345-6789").chatId, "abc12345-6789");
  assert.equal(parseChatUrl("https://claude.ai/chat/0f1e2d3c-aaaa-bbbb").source, "claude_web");
  assert.equal(parseChatUrl("https://gemini.google.com/app/1a2b3c4d5e6f").source, "gemini");
  assert.equal(parseChatUrl("https://gemini.google.com/u/1/app/1a2b3c4d5e6f").chatId, "1a2b3c4d5e6f");
  assert.equal(parseChatUrl(CHAT + "?model=x#frag").chatId, "abc12345-6789");
});

test("non-chats are not chats", () => {
  for (const url of ["https://chatgpt.com/", "https://claude.ai/new", "https://gemini.google.com/app",
    "https://evil.com/c/abc12345-6789", "http://chatgpt.com/c/abc12345-6789",
    "https://chatgpt.com.evil.com/c/abc12345-6789", "not a url", ""]) {
    assert.equal(parseChatUrl(url), null, url);
  }
  assert.ok(isChatSite("https://claude.ai/new"));
  assert.ok(!isChatSite("https://example.com"));
});

// --- When a tick counts ----------------------------------------------------------------------

test("ticks only on a tagged chat, focused window, user active", () => {
  const base = { url: CHAT, windowFocused: true, idleState: "active", tags: TAGS };
  assert.equal(tickTarget(base), "chatgpt:abc12345-6789\nlearningequality/kolibri");
  assert.equal(tickTarget({ ...base, windowFocused: false }), null);
  assert.equal(tickTarget({ ...base, idleState: "idle" }), null);
  assert.equal(tickTarget({ ...base, idleState: "locked" }), null);
  assert.equal(tickTarget({ ...base, tags: {} }), null);                    // untagged
  assert.equal(tickTarget({ ...base, url: "https://chatgpt.com/c/other-chat-1" }), null);
  assert.equal(tickTarget({ ...base, url: undefined }), null);
});

function tenMinutes() {
  let ticks = {};
  const target = tickTarget({ url: CHAT, windowFocused: true, idleState: "active", tags: TAGS });
  for (let t = T0; t < T0 + 10 * MIN; t += 30 * 1000) ticks = addTick(ticks, target, t);
  return ticks;
}

test("10 minutes on a tagged chat is 10-12 minutes on the server (issue E3)", async () => {
  const [payload] = await buildPayloads({ ticks: tenMinutes(), now: T0 + 11 * MIN, version: "0.1.0" });
  const minutes = payload.intervals.reduce(
    (sum, i) => sum + (Date.parse(i.end) - Date.parse(i.start)), 0) / MIN;
  assert.ok(minutes >= 10 && minutes <= 12, `${minutes}`);
});

test("payloads follow the strict ingest contract and hide the chat id", async () => {
  const [payload] = await buildPayloads({ ticks: tenMinutes(), now: T0 + 11 * MIN, version: "0.1.0" });
  assert.deepEqual(Object.keys(payload).sort(), ["client", "intervals", "repo", "source"]);
  assert.deepEqual(payload.client, { name: "extension", version: "0.1.0" });
  assert.equal(payload.source, "chatgpt");
  const [interval] = payload.intervals;
  assert.deepEqual(Object.keys(interval).sort(), ["end", "kind", "ref", "start"]);
  assert.equal(interval.ref, createHash("sha256").update("chatgpt:abc12345-6789").digest("hex"));
  assert.ok(!JSON.stringify(payload).includes("abc12345"));
  assert.match(interval.start, /^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$/);
});

test("a growing chat keeps its start; finished blocks aren't re-sent", async () => {
  let ticks = tenMinutes();
  const first = await buildPayloads({ ticks, now: T0 + 11 * MIN, version: "x" });
  const target = Object.keys(ticks)[0];
  for (let t = T0 + 10 * MIN; t < T0 + 15 * MIN; t += 30 * 1000) ticks = addTick(ticks, target, t);
  const second = await buildPayloads({ ticks, now: T0 + 16 * MIN, lastSuccessAt: T0 + 11 * MIN, version: "x" });
  assert.equal(second[0].intervals[0].start, first[0].intervals[0].start);
  assert.ok(second[0].intervals[0].end > first[0].intervals[0].end);
  const later = await buildPayloads({ ticks, now: T0 + 3 * 60 * MIN, lastSuccessAt: T0 + 2 * 60 * MIN, version: "x" });
  assert.deepEqual(later, []);
});

test("old ticks are pruned and never uploaded", async () => {
  const target = "chatgpt:abc12345-6789\nlearningequality/kolibri";
  const now = T0 + 15 * 24 * 60 * MIN;
  const ticks = { [target]: [T0, now - MIN] };
  assert.deepEqual(prune(ticks, now), { [target]: [now - MIN] });
  assert.deepEqual(prune({ [target]: [T0] }, now), {});
  const payloads = await buildPayloads({ ticks, now, version: "x" });
  assert.equal(payloads[0].intervals.length, 1);
});

test("big backlogs are split at 500 intervals", async () => {
  const target = "claude_web:0f1e2d3c-aaaa\norg/repo";
  const times = Array.from({ length: 1200 }, (_, n) => T0 + n * 10 * MIN);
  const now = T0 + 1200 * 10 * MIN;
  const payloads = await buildPayloads({ ticks: { [target]: times }, now, version: "x" });
  assert.deepEqual(payloads.map((p) => p.intervals.length), [500, 500, 200]);
});

test("each repo gets its own request", async () => {
  const ticks = { "gemini:1a2b3c4d5e6f\na/one": [T0], "gemini:9z8y7x6w5v\nb/two": [T0] };
  const payloads = await buildPayloads({ ticks, now: T0 + MIN, version: "x" });
  assert.deepEqual(payloads.map((p) => p.repo), ["a/one", "b/two"]);
});

test("today's tracked time per chat", () => {
  const got = trackedSince(tenMinutes(), T0);
  assert.equal(got["chatgpt:abc12345-6789"], 11.5 * MIN);   // 9.5 min of ticks + 2 min tail
});

test("one chat used twice in a day: both sessions are uploaded and counted", async () => {
  // 11:00-11:30 and 13:30-14:00 IST on the same chat, uploading every 15 minutes.
  const target = "chatgpt:abc12345-6789\nlearningequality/kolibri";
  const at = (hhmm) => Date.parse(`2026-12-02T${hhmm}:00+05:30`);
  const span = (from, to) => {
    const out = [];
    for (let t = at(from); t <= at(to); t += 30 * 1000) out.push(t);
    return out;
  };
  const server = new Map();   // (ref, start) -> end, like the ingest upsert key
  let lastSuccessAt = 0;
  let ticks = {};
  const uploadAt = async (hhmm) => {
    const now = at(hhmm);
    for (const p of await buildPayloads({ ticks, now, lastSuccessAt, version: "x" })) {
      for (const i of p.intervals) {
        const key = `${i.ref}|${i.start}`;
        if (!server.has(key) || server.get(key) < i.end) server.set(key, i.end);
      }
    }
    lastSuccessAt = now;
  };
  const record = (from, to) => { ticks = { [target]: [...(ticks[target] || []), ...span(from, to)] }; };

  record("11:00", "11:15"); await uploadAt("11:15");
  record("11:15", "11:30"); await uploadAt("11:30"); await uploadAt("11:45");
  await uploadAt("12:00"); await uploadAt("13:30");
  record("13:30", "13:45"); await uploadAt("13:45");
  record("13:45", "14:00"); await uploadAt("14:00"); await uploadAt("14:15");

  const rows = [...server].map(([key, end]) => [key.split("|")[1], end]).sort();
  assert.deepEqual(rows, [
    ["2026-12-02T05:30:00Z", "2026-12-02T06:02:00Z"],   // 11:00-11:32 IST
    ["2026-12-02T08:00:00Z", "2026-12-02T08:32:00Z"],   // 13:30-14:02 IST
  ]);
  assert.equal(trackedSince(ticks, at("00:00"))["chatgpt:abc12345-6789"], 64 * MIN);
});

test("today's summary adds every tagged chat since IST midnight", () => {
  const other = "https://claude.ai/chat/0f1e2d3c-4b5a-6978-8796-a5b4c3d2e1f0";
  const tags = { ...TAGS, "claude_web:0f1e2d3c-4b5a-6978-8796-a5b4c3d2e1f0": { repo: "learningequality/kolibri", taggedAt: T0 } };
  let ticks = tenMinutes();
  const target = tickTarget({ url: other, windowFocused: true, idleState: "active", tags });
  for (let t = T0 + 20 * MIN; t < T0 + 25 * MIN; t += 30 * 1000) ticks = addTick(ticks, target, t);
  const midnight = Date.parse("2026-12-02T00:00:00+05:30");
  const { ms, chats } = todaySummary(ticks, midnight);
  assert.equal(chats, 2);
  assert.ok(ms >= 15 * MIN && ms <= 18 * MIN, `${ms / MIN}`);
  assert.deepEqual(todaySummary({}, midnight), { ms: 0, chats: 0 });
  assert.deepEqual(todaySummary(ticks, T0 + 60 * MIN), { ms: 0, chats: 0 });   // all before "today"
});
