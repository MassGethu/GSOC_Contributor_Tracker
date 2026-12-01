import { ago } from "./lib/format.js";
import { api, load, originPattern, save } from "./lib/store.js";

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

async function showUploads() {
  const { upload, tags } = await load("upload", "tags");
  $("uploads").hidden = false;
  $("last-upload").textContent = upload.lastResult
    ? `${ago(upload.lastSuccessAt)} · ${upload.lastResult.accepted} new, ${upload.lastResult.updated} extended`
    : ago(upload.lastSuccessAt);
  $("tag-count").textContent = String(Object.keys(tags).length);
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
