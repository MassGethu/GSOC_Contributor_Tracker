# Antigravity: research spike (C5, #17)

Status: research done 3 Dec 2026. Recommendation 2 (the parser) is built: `companion/antigravity.py`,
format notes in `docs/formats.md`, "Antigravity".

The question in #17 was: can we read session timestamps and the working folder from
`~/.gemini/antigravity*/conversations/*.pb` without the schema? Short answer: **we probably
don't need to.** Antigravity now writes a plain JSONL transcript per conversation and has
documented hooks that give the workspace path. The `.pb` files are the wrong door.

## What we found

| Route | What it gives | Verdict |
|---|---|---|
| **`conversations/*.pb`** (the plan in #17) | Undocumented Protocol Buffers. Community reports call them encrypted; newer IDE versions also keep an SQLite index (`state.vscdb`, `conversation_summaries.db`). | **Drop.** Unreadable without reverse engineering, and the layout has moved before. |
| **`brain/<conversationId>/.system_generated/logs/transcript.jsonl`** | Official, per conversation, JSON lines. Paths documented per surface: `~/.gemini/antigravity` (App), `~/.gemini/antigravity-ide` (IDE), `~/.gemini/antigravity-cli` (CLI). | **Most promising.** Same shape of job as our Claude Code parser. The per-line fields (timestamp? role? cwd?) are **not documented**; that is the one thing left to check. |
| **Hooks** (`~/.gemini/config/hooks.json`, global) | Each hook gets JSON with `conversationId`, `workspacePaths`, `cwd`, `transcriptPath`, event name. Events: `SessionStart`, `PreInvocation`, `PostInvocation`, `PreToolUse`, `PostToolUse`, `Stop`. No timestamp field, but the hook can note the time itself. | **Fallback / helper.** Gives the workspace for repo matching. Needs a one-time install on each student's machine and only sees conversations from then on. The payload also includes `lastUserInput` (the prompt text), which our hook must ignore and never store. |
| **Hackatime in Antigravity** | Hackatime documents Antigravity as an editor: its installer sets up the WakaTime extension. | **Works today for editor time.** Students using Antigravity get editor time under `hackatime`, as with VS Code, once they run the Hackatime installer. It does not cover time spent talking to the agent. |

On the maintainer's machine (names only, no file contents read): Antigravity IDE is installed;
`~/.gemini/antigravity-ide/brain/` holds 4 conversations, 3 of them with a `transcript.jsonl`;
`conversations/` holds 3 `.pb` files.

## What the transcripts contain (checked 3 Dec, field names only)

A key-only script read the maintainer's 3 IDE conversations (1,244 lines, 0 unparseable). It
printed field names, value types and short code-like values (`type`, `source`, `status`), never
message text.

- **Two files per conversation:** `transcript.jsonl` and `transcript_full.jsonl`, in
  `brain/<conversationId>/.system_generated/logs/`.
- **Every line has `created_at`**, an ISO timestamp in UTC (`…Z`), plus `step_index`, `type`,
  `source` and `status`; most also have `content`, and agent steps have `tool_calls`.
- **User messages are unambiguous:** `type = USER_INPUT` always comes with
  `source = USER_EXPLICIT` (29 of 29 in `transcript.jsonl`). Everything else is `source = MODEL`
  or `SYSTEM` (types like `PLANNER_RESPONSE`, `CODE_ACTION`, `VIEW_FILE`, `RUN_COMMAND`).
  So the "user-message timestamps only" rule (master context rule 3) works exactly as for
  `claude_code`.
- **No workspace field on any line.** In `transcript.jsonl` there are no absolute paths at all;
  in `transcript_full.jsonl` the agent's tool calls carry them (`Cwd`, `TargetFile`,
  `AbsolutePath`, …): 35–156 tool calls with an absolute path per conversation, every
  conversation had some.
- `status` is `DONE`, or `RUNNING` for a step still in progress, so a live session grows the
  way our API already allows (same `(source, ref, start)`, later `end`).

**Repo matching, then:** walk the absolute paths from `transcript_full.jsonl` tool calls up to a
git root and match its remotes, as the companion already does for `cwd`. Paths are used only on
the student's machine and never sent. A conversation with no tool calls (pure chat, no files
touched) has no path and is skipped, like any unmatched session. If that drops too much real
work in the pilot, add the optional hook below, which gets `workspacePaths` directly.

A sanitised fixture (C1 rules: timestamps shifted, text replaced, paths rewritten) is
straightforward to make from these files.

## Recommendation

1. **Now, no code:** tell students who code in Antigravity to run the Hackatime installer.
   Their editor time then counts like anyone else's.
2. **v1.1:** an `antigravity` parser in the companion, about a day with fixtures and tests:
   - times: `created_at` of lines with `type = USER_INPUT` and `source = USER_EXPLICIT`, through
     `core.intervals.sessionize`, exactly like `claude_code`;
   - repo: from absolute paths in `transcript_full.jsonl` tool calls, walked up to a git root;
   - id sent as `sha256("antigravity:<conversationId>")`; nothing else leaves the machine;
   - fail closed: skip unknown lines and conversations it can't match (the format has no
     stability promise), and test against fixtures.

   Covers the IDE (`~/.gemini/antigravity-ide`), and the App and CLI by the same path pattern.
   The server already accepts `antigravity` (API.md §1); no API change.
3. **Only if the pilot shows many unmatched conversations:** an optional global hook
   (`SessionStart`) that writes the conversation id, `workspacePaths` and the time to a local
   file for the parser to join on. It must ignore `lastUserInput` (the prompt text).
4. **Not** the `.pb` files.

## Sources

- [Antigravity hooks documentation](https://antigravity.google/docs/hooks/)
- [Hackatime: Antigravity editor setup](https://hackatime.hackclub.com/docs/editors/antigravity)
- [Kerrick Long: A Power User Guide for Google Antigravity](https://kerrick.blog/posts/2026/a-power-user-guide-for-google-antigravity/) (`.pb` files described as encrypted)
- [Antigravity-Database-Manager](https://github.com/ag-donald/Antigravity-Database-Manager) (community; index layout)
- [Google AI forum: reading Antigravity conversations from other programs](https://discuss.ai.google.dev/t/how-can-we-read-conversations-that-we-ve-had-with-our-antigravity-assistants-from-other-programs/134342)
- [Hooking into the Antigravity harness with Google Cloud Observability](https://medium.com/google-cloud/hooking-into-the-antigravity-harness-with-google-cloud-observability-18de38bd6667) (`transcript_full.jsonl`)
