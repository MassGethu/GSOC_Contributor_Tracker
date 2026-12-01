import { isChatSite, parseChatUrl, SOURCE_NAMES } from "./lib/chat.js";
import { ago, duration, istMidnight } from "./lib/format.js";
import { load, save } from "./lib/store.js";
import { todaySummary, trackedSince } from "./lib/tracker.js";

const $ = (id) => document.getElementById(id);

function show(view) {
  for (const el of document.querySelectorAll(".view")) el.hidden = el.id !== `view-${view}`;
}

function renderUpload(upload) {
  const foot = document.querySelector(".foot");
  foot.classList.toggle("bad", Boolean(upload.lastError));
  $("upload-state").textContent = upload.lastError
    ? upload.lastError
    : upload.lastSuccessAt ? `Uploaded ${ago(upload.lastSuccessAt).toLowerCase()}` : "Not uploaded yet";
  $("upload-state").title = $("upload-state").textContent;
}

async function renderToday() {
  const { ticks } = await load("ticks");
  const { ms, chats } = todaySummary(ticks, istMidnight());
  $("today").hidden = false;
  $("today-total").textContent = chats ? duration(ms) : "Nothing yet";
  $("today-chats").textContent = chats ? `across ${chats} chat${chats === 1 ? "" : "s"}` : "tag a chat to start";
}

async function renderChat(chat, justTagged = false) {
  const { tags, ticks, repos } = await load("tags", "ticks", "repos");
  const tag = tags[chat.key];
  const name = SOURCE_NAMES[chat.source];
  $("chat-title").textContent = `${name} chat`;
  $("dot").className = `dot${tag ? " on" : ""}${tag && justTagged ? " just-tagged" : ""}`;

  if (tag) {
    const today = trackedSince(ticks, istMidnight())[chat.key] || 0;
    $("chat-state").textContent = `Tracking for ${tag.repo} · ${duration(today)} today`;
  } else {
    $("chat-state").textContent = "Not tracked";
  }

  const select = $("repo");
  select.replaceChildren(...repos.list.map((name) =>
    Object.assign(document.createElement("option"), { value: name, textContent: name })));
  // Default to the repo the student last tagged a chat for (most students have one).
  const recent = Object.values(tags).sort((a, b) => b.taggedAt - a.taggedAt)
    .map((t) => t.repo).find((repo) => repos.list.includes(repo));
  const preferred = tag?.repo ?? recent;
  if (preferred && repos.list.includes(preferred)) select.value = preferred;
  const noRepo = repos.list.length === 0;
  $("repo-field").hidden = Boolean(tag) || repos.list.length < 2;   // one repo: nothing to pick
  $("no-repo").hidden = !noRepo || Boolean(tag);
  $("tag").hidden = Boolean(tag);
  $("tag").disabled = noRepo;
  $("untag").hidden = !tag;
}

async function main() {
  const { settings, upload } = await load("settings", "upload");
  renderUpload(upload);
  if (!settings.server || !settings.token) return show("setup");

  // The tracker's own pages: only ever the configured server, never a page-supplied URL.
  let dashboard = null;
  try { dashboard = new URL("/dashboard/", settings.server); } catch { /* bad address: no link */ }
  if (dashboard && (dashboard.protocol === "https:" || ["localhost", "127.0.0.1"].includes(dashboard.hostname))) {
    $("open-dashboard").hidden = false;
    $("open-dashboard").addEventListener("click", (event) => {
      event.preventDefault();
      chrome.tabs.create({ url: dashboard.href });
    });
  }
  await renderToday();

  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  const url = tab?.url || "";
  const chat = parseChatUrl(url);
  if (!chat) return show(isChatSite(url) ? "new" : "other");

  show("chat");
  await chrome.runtime.sendMessage({ type: "active-here", url });
  await renderChat(chat);

  $("tag").addEventListener("click", async () => {
    const { tags, repos } = await load("tags", "repos");
    const repo = $("repo").value || repos.list[0];
    if (!repo) return;
    await save({ tags: { ...tags, [chat.key]: { repo, taggedAt: Date.now() } } });
    await chrome.runtime.sendMessage({ type: "active-here", url });
    await renderChat(chat, true);
    await renderToday();
    $("untag").focus();
  });

  $("untag").addEventListener("click", async () => {
    const { tags } = await load("tags");
    const { [chat.key]: _removed, ...rest } = tags;
    // Time already recorded stays and is still uploaded; nothing new is timed.
    await save({ tags: rest });
    await renderChat(chat);
    $("tag").focus();
  });
}

$("open-settings").addEventListener("click", () => chrome.runtime.openOptionsPage());
$("setup").addEventListener("click", () => chrome.runtime.openOptionsPage());
$("upload-now").addEventListener("click", async () => {
  const button = $("upload-now");
  if (button.disabled) return;
  button.disabled = true;                       // one upload at a time
  $("upload-state").textContent = "Uploading…";
  try {
    renderUpload(await chrome.runtime.sendMessage({ type: "upload-now" }) || (await load("upload")).upload);
  } finally {
    button.disabled = false;
  }
});

main();
