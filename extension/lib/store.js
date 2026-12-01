// Everything the extension keeps lives in chrome.storage.local, on this computer only.
//   settings: { server, token }
//   repos:    { githubUsername, list: ["owner/name"], checkedAt }
//   tags, ticks: see lib/tracker.js
//   upload:   { lastSuccessAt, lastAttemptAt, lastError, lastResult }

const DEFAULTS = {
  settings: { server: "", token: "" },
  repos: { githubUsername: "", list: [], checkedAt: 0 },
  tags: {},
  ticks: {},
  upload: { lastSuccessAt: 0, lastAttemptAt: 0, lastError: "", lastResult: null },
};

export async function load(...keys) {
  const got = await chrome.storage.local.get(keys);
  return Object.fromEntries(keys.map((k) => [k, got[k] ?? structuredClone(DEFAULTS[k])]));
}

export function save(values) {
  return chrome.storage.local.set(values);
}

export const VERSION = chrome.runtime.getManifest().version;

/** Tracker origin as a permission pattern, e.g. "https://tracker.example.org/*". */
export function originPattern(server) {
  return `${new URL(server).origin}/*`;
}

/** Call the tracker API. Throws Error with `.status` (null for network errors). */
export async function api(settings, method, path, body) {
  let response;
  try {
    response = await fetch(settings.server.replace(/\/+$/, "") + path, {
      method,
      headers: {
        Authorization: `Token ${settings.token}`,
        Accept: "application/json",
        ...(body ? { "Content-Type": "application/json" } : {}),
      },
      body: body ? JSON.stringify(body) : undefined,
      credentials: "omit",        // token auth only; never send the site's cookies
    });
  } catch (err) {
    const error = new Error(`Couldn't reach the tracker (${err.message})`);
    error.status = null;
    throw error;
  }
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const error = new Error(describe(response.status, data));
    error.status = response.status;
    throw error;
  }
  return data;
}

function describe(status, data) {
  if (status === 401) return "The token wasn't accepted. Paste it again from the Token page.";
  if (status === 403) return "Accept the privacy page on the tracker website first.";
  if (status === 422) return "That repo isn't registered any more. Re-tag the chat.";
  return `The tracker answered ${status}: ${JSON.stringify(data).slice(0, 200)}`;
}
