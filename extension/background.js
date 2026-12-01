// Service worker (E3). Two alarms drive everything:
//   "tick"   every 30 s: if the focused window's active tab is a tagged chat and the
//            student isn't idle, record one timestamp for that chat.
//   "upload" every 15 min: turn the timestamps into intervals and upload them.
// No content scripts and no page access: only the tab's URL, for tagged-chat matching.

import { api, load, save, VERSION } from "./lib/store.js";
import {
  IDLE_SECONDS, TICK_MINUTES, UPLOAD_MINUTES, addTick, buildPayloads, prune, tickTarget,
} from "./lib/tracker.js";

function ensureAlarms() {
  chrome.alarms.create("tick", { periodInMinutes: TICK_MINUTES });
  chrome.alarms.create("upload", { periodInMinutes: UPLOAD_MINUTES });
}

chrome.runtime.onInstalled.addListener(({ reason }) => {
  ensureAlarms();
  if (reason === "install") chrome.runtime.openOptionsPage();
});
chrome.runtime.onStartup.addListener(ensureAlarms);

chrome.alarms.onAlarm.addListener((alarm) => {
  if (alarm.name === "tick") tick().catch((err) => console.warn("tick failed", err));
  if (alarm.name === "upload") upload().catch((err) => console.warn("upload failed", err));
});

async function tick() {
  const now = Date.now();
  const [win, idleState] = await Promise.all([
    chrome.windows.getLastFocused({ windowTypes: ["normal"] }).catch(() => null),
    chrome.idle.queryState(IDLE_SECONDS),
  ]);
  if (!win || !win.focused) return;
  const [tab] = await chrome.tabs.query({ active: true, windowId: win.id });
  // Without the `tabs` permission, tab.url is only visible for the chat sites in
  // host_permissions, which is all we need.
  await record(tab?.url, idleState, now);
}

// One writer for `ticks`: the alarm and the popup both go through here, so two
// read-modify-writes can never interleave and drop a tick.
let writing = Promise.resolve();

function record(url, idleState, now) {
  writing = writing.then(async () => {
    const { tags, ticks } = await load("tags", "ticks");
    const target = tickTarget({ url, windowFocused: true, idleState, tags });
    if (target) await save({ ticks: prune(addTick(ticks, target, now), now) });
  }).catch((err) => console.warn("record failed", err));
  return writing;
}

let uploading = null;

/** Upload everything new. Safe to call twice: the second call waits for the first. */
export function upload() {
  uploading ??= doUpload().finally(() => { uploading = null; });
  return uploading;
}

async function doUpload() {
  const { settings, ticks, upload: state } = await load("settings", "ticks", "upload");
  if (!settings.server || !settings.token) return state;
  const startedAt = Date.now();
  const payloads = await buildPayloads({
    ticks: prune(ticks, startedAt), now: startedAt, lastSuccessAt: state.lastSuccessAt,
    version: VERSION });
  const result = { accepted: 0, updated: 0, duplicates: 0, requests: payloads.length };
  let lastError = "";
  for (const payload of payloads) {
    try {
      const response = await api(settings, "POST", "/api/v1/ingest/", payload);
      for (const key of ["accepted", "updated", "duplicates"]) result[key] += response[key] || 0;
    } catch (err) {
      lastError = err.message;
      // 422: the repo was removed on the website. Those intervals can never be
      // accepted, so skip them instead of retrying forever. Anything else: stop and
      // retry everything next time (the server ignores what it already has).
      if (err.status !== 422) {
        const next = { ...state, lastAttemptAt: startedAt, lastError };
        await save({ upload: next });
        return next;
      }
    }
  }
  const next = { lastSuccessAt: startedAt, lastAttemptAt: startedAt, lastError, lastResult: result };
  await save({ upload: next });
  return next;
}

chrome.runtime.onMessage.addListener((message, _sender, reply) => {
  // The student just tagged this chat or opened the popup on it: they're here and
  // active right now, so count this moment instead of waiting up to 30 s for the alarm.
  if (message?.type === "active-here" && typeof message.url === "string") {
    record(message.url, "active", Date.now()).then(() => reply(true));
    return true;
  }
  if (message?.type === "upload-now") {
    upload().then(reply, (err) => reply({ lastError: err.message }));
    return true;   // reply asynchronously
  }
  return false;
});
