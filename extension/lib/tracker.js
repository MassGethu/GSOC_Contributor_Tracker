// What the extension records and uploads (E3). Pure functions: background.js feeds
// them Chrome's state and storage, tests feed them plain objects.
//
// Storage shapes (chrome.storage.local):
//   tags:  { "<source>:<chat id>": { repo: "owner/name", taggedAt: ms } }
//   ticks: { "<source>:<chat id>\n<repo>": [ms, ms, ...] }   // one per 30 s alarm
// Raw chat IDs never leave the browser: uploads carry sha256("<source>:<chat id>").

import { sessionize, splitLong, toIso } from "./intervals.js";
import { parseChatUrl } from "./chat.js";

export const TICK_MINUTES = 0.5;          // Chrome's minimum alarm period
export const UPLOAD_MINUTES = 15;         // master context §13, 1 Dec
export const IDLE_SECONDS = 60;
export const MAX_AGE = 14 * 24 * 60 * 60 * 1000;
const AGE_MARGIN = 10 * 60 * 1000;        // stay clear of the server's 14-day edge
const RESEND_MARGIN = 20 * 60 * 1000;     // blocks that may still have grown
export const MAX_PER_REQUEST = 500;

/**
 * The tick group to add a tick to, or null. A tick only counts when the active tab of
 * the focused window is a chat the student tagged, and Chrome says they're not idle.
 */
export function tickTarget({ url, windowFocused, idleState, tags }) {
  if (!windowFocused || idleState !== "active") return null;
  const chat = parseChatUrl(url || "");
  if (!chat || !tags[chat.key]) return null;
  return `${chat.key}\n${tags[chat.key].repo}`;
}

export function addTick(ticks, target, now) {
  const list = ticks[target] || [];
  return { ...ticks, [target]: [...list, now] };
}

/** Drop ticks the server would reject anyway, and empty groups. */
export function prune(ticks, now) {
  const oldest = now - MAX_AGE;
  const out = {};
  for (const [group, list] of Object.entries(ticks)) {
    const kept = list.filter((t) => t >= oldest);
    if (kept.length) out[group] = kept;
  }
  return out;
}

async function sha256Hex(text) {
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

/**
 * Upload requests for everything that changed since the last successful upload.
 * Each chat's ticks are re-sessionized whole, so a block that grew keeps its `start`
 * and the server extends its `end` (API.md §3).
 */
export async function buildPayloads({ ticks, now, lastSuccessAt = 0, version }) {
  const oldest = now - MAX_AGE + AGE_MARGIN;
  const since = lastSuccessAt ? lastSuccessAt - RESEND_MARGIN : 0;
  const grouped = new Map();
  for (const [group, times] of Object.entries(ticks)) {
    const [key, repo] = group.split("\n");
    const source = key.slice(0, key.indexOf(":"));
    const ref = await sha256Hex(key);
    for (const [start, end] of splitLong(sessionize(times))) {
      if (start < oldest || end < since) continue;
      const id = `${source}\n${repo}`;
      if (!grouped.has(id)) grouped.set(id, []);
      grouped.get(id).push({ start: toIso(start), end: toIso(end), kind: "human", ref });
    }
  }
  const payloads = [];
  for (const [id, intervals] of [...grouped].sort()) {
    const [source, repo] = id.split("\n");
    intervals.sort((a, b) => a.start.localeCompare(b.start) || a.ref.localeCompare(b.ref));
    for (let i = 0; i < intervals.length; i += MAX_PER_REQUEST) {
      payloads.push({
        client: { name: "extension", version },
        source,
        repo,
        intervals: intervals.slice(i, i + MAX_PER_REQUEST),
      });
    }
  }
  return payloads;
}

/** Tracked milliseconds per chat key since `from` (for the popup's "today"). */
export function trackedSince(ticks, from) {
  const out = {};
  for (const [group, times] of Object.entries(ticks)) {
    const key = group.split("\n")[0];
    for (const [s, e] of sessionize(times.filter((t) => t >= from))) {
      out[key] = (out[key] || 0) + (e - s);
    }
  }
  return out;
}

/**
 * Today's tracked chat time across every tagged chat (IST day), for the popup's
 * "Today" line. Only the focused window's active tab ever ticks, so chats never
 * overlap and a plain sum is right.
 */
export function todaySummary(ticks, midnight) {
  const perChat = trackedSince(ticks, midnight);
  const chats = Object.values(perChat).filter((ms) => ms > 0);
  return { ms: chats.reduce((a, b) => a + b, 0), chats: chats.length };
}
