import { SOURCE_NAMES } from "./lib/chat.js";
import { ago, duration, istMidnight } from "./lib/format.js";
import { api, load, originPattern, save } from "./lib/store.js";
import { trackedSince } from "./lib/tracker.js";

const $ = (id) => document.getElementById(id);

function setResult(text, ok) {
  $("result").textContent = text;
  $("result").className = `result ${ok ? "ok" : "bad"}`;
}

function normaliseServer(raw) {
  let url;
  try {
    url = new URL(raw.trim());
  } catch {
    return null;
  }
  const local = ["localhost", "127.0.0.1"].includes(url.hostname);
  if (url.protocol !== "https:" && !(local && url.protocol === "http:")) return null;
  return url.origin;
}

async function fetchRepos(settings) {
  const me = await api(settings, "GET", "/api/v1/me/repos/");
  const repos = { githubUsername: me.github_username, checkedAt: Date.now(),
                  list: (me.repos || []).map((r) => r.full_name) };
  await save({ repos });
  return repos;
}

function showRepos(repos) {
  $("account").hidden = false;
  document.querySelector("h1").textContent = "Extension settings";
  $("who").textContent = `Signed in as ${repos.githubUsername}`;
  const list = $("repo-list");
  list.replaceChildren(...(repos.list.length ? repos.list : ["No repo yet: register one on the website."])
    .map((name) => Object.assign(document.createElement("li"), { textContent: name })));
}

function cell(text, className) {
  return Object.assign(document.createElement("td"), { textContent: text, className: className || "" });
}

async function showTags() {
  const { tags, ticks } = await load("tags", "ticks");
  const today = trackedSince(ticks, istMidnight());
  const entries = Object.entries(tags).sort((a, b) => b[1].taggedAt - a[1].taggedAt);
  $("no-tags").hidden = entries.length > 0;
  $("tag-table").hidden = entries.length === 0;
  $("tag-rows").replaceChildren(...entries.map(([key, tag]) => {
    const [source, chatId] = [key.slice(0, key.indexOf(":")), key.slice(key.indexOf(":") + 1)];
    const row = document.createElement("tr");
    const time = today[key] || 0;
    // The chat ID stays on this computer; show only its end so chats can be told apart.
    row.append(cell(`${SOURCE_NAMES[source] || source} …${chatId.slice(-6)}`),
               cell(tag.repo, "mono"), cell(duration(time), time ? "" : "zero"));
    const untag = Object.assign(document.createElement("button"), {
      type: "button", className: "btn-link", textContent: "Untag" });
    untag.addEventListener("click", async () => {
      const { tags: current } = await load("tags");
      delete current[key];
      await save({ tags: current });
      showTags();
    });
    const actions = document.createElement("td");
    actions.append(untag);
    row.append(actions);
    return row;
  }));
}

async function showUploads() {
  const { upload } = await load("upload");
  $("uploads").hidden = false;
  $("last-upload").textContent = upload.lastResult
    ? `${ago(upload.lastSuccessAt)} · ${upload.lastResult.accepted} new, ${upload.lastResult.updated} extended`
    : ago(upload.lastSuccessAt);
  await showTags();
  $("upload-error").hidden = !upload.lastError;
  $("upload-error").textContent = upload.lastError;
}

$("connect").addEventListener("submit", async (event) => {
  event.preventDefault();
  const server = normaliseServer($("server").value);
  const token = $("token").value.trim();
  if (!server) return setResult("Use the tracker's https:// address.", false);
  if (!token) return setResult("Paste your ingest token.", false);

  // Ask Chrome for access to exactly this server (must happen in the click).
  const granted = await chrome.permissions.request({ origins: [originPattern(server)] });
  if (!granted) return setResult("The extension needs permission to talk to the tracker.", false);

  $("save").disabled = true;
  setResult("Checking…", true);
  try {
    const settings = { server, token };
    const repos = await fetchRepos(settings);
    await save({ settings });
    $("server").value = server;
    setResult("Connected.", true);
    showRepos(repos);
    showUploads();
  } catch (err) {
    setResult(err.message, false);
  } finally {
    $("save").disabled = false;
  }
});

$("refresh").addEventListener("click", async () => {
  const { settings } = await load("settings");
  try {
    showRepos(await fetchRepos(settings));
  } catch (err) {
    setResult(err.message, false);
  }
});

$("upload-now").addEventListener("click", async () => {
  $("upload-now").disabled = true;
  $("upload-now").textContent = "Uploading…";
  await chrome.runtime.sendMessage({ type: "upload-now" });
  await showUploads();
  $("upload-now").disabled = false;
  $("upload-now").textContent = "Upload now";
});

(async () => {
  const { settings, repos } = await load("settings", "repos");
  $("server").value = settings.server;
  $("token").value = settings.token;
  if (settings.token && repos.githubUsername) {
    showRepos(repos);
    showUploads();
  }
})();

// Keep the page live while it's open: new ticks, tags and uploads show up as they happen.
chrome.storage.onChanged.addListener((changes, area) => {
  if (area !== "local" || $("uploads").hidden) return;
  if (changes.ticks || changes.tags) showTags();
  if (changes.upload) showUploads();
});
