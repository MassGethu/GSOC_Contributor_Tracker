// Which AI chat a tab is showing, read from its URL only (E2). The extension never
// reads page content: no content scripts, no DOM access (master context §10, rule 1).

const PATTERNS = [
  // chatgpt.com/c/<id>, chatgpt.com/g/<gpt or project>/c/<id>
  { source: "chatgpt", hosts: ["chatgpt.com", "chat.openai.com"],
    path: /^\/(?:g\/[^/]+\/)?c\/([A-Za-z0-9-]{8,})\/?$/ },
  // claude.ai/chat/<uuid>
  { source: "claude_web", hosts: ["claude.ai"], path: /^\/chat\/([A-Za-z0-9-]{8,})\/?$/ },
  // gemini.google.com/app/<id>, /u/<n>/app/<id>, /gem/<gem>/<id>
  { source: "gemini", hosts: ["gemini.google.com"],
    path: /^(?:\/u\/\d+)?\/(?:app|gem\/[^/]+)\/([A-Za-z0-9_-]{8,})\/?$/ },
];

export const SOURCE_NAMES = { chatgpt: "ChatGPT", claude_web: "Claude", gemini: "Gemini" };

/** {source, chatId, key} for a supported chat URL, else null (including new, unsaved chats). */
export function parseChatUrl(url) {
  let parsed;
  try {
    parsed = new URL(url);
  } catch {
    return null;
  }
  if (parsed.protocol !== "https:") return null;
  for (const { source, hosts, path } of PATTERNS) {
    if (!hosts.includes(parsed.hostname)) continue;
    const match = parsed.pathname.match(path);
    if (!match) return null;
    const chatId = match[1];
    return { source, chatId, key: `${source}:${chatId}` };
  }
  return null;
}

/** True for a page on one of the supported chat sites, even if it isn't a chat yet. */
export function isChatSite(url) {
  try {
    const host = new URL(url).hostname;
    return PATTERNS.some((p) => p.hosts.includes(host));
  } catch {
    return false;
  }
}
