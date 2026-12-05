# Agent log formats (C1)

What the companion reads, and the traps in each format. Written from a census of real
logs on a maintainer's machine (Claude Code desktop app and Codex Desktop, Dec 2026),
counting record **types and field names only** (no message content was read or kept),
plus ccstory's parser (MIT, github.com/atomchung/ccstory) for the Codex CLI format.

The fixtures in `fixtures/` reproduce every case below with synthetic content
(`fixtures/make_fixtures.py`; expected results in `fixtures/expected.json`).

The one rule for all of them: **count only messages a human typed.** An agent working for 40
minutes on one prompt is not 40 minutes of student effort (API.md §4).

## Claude Code

**Where:** `~/.claude/projects/<encoded cwd>/<session id>.jsonl`. The folder name is the
cwd with `/` and `.` replaced by `-`. Don't decode it (it's lossy); read `cwd` from the
records instead.

**Skip `subagents/`.** Subagent transcripts live in
`<project>/<session id>/subagents/agent-*.jsonl` (older versions:
`<project>/subagents/`). Their "user" records are prompts written by the main agent.

**Records** are one JSON object per line with a `type`. Most types are bookkeeping
(`assistant`, `attachment`, `mode`, `file-history-snapshot`, `queue-operation`,
`custom-title`, `system`, …); some have no `timestamp` or `cwd`. Only `type: "user"`
can be a human message, and most `user` records are **not**:

| `user` record | Human? | How to tell |
|---|---|---|
| Tool output fed back to the model | no | `message.content` is a list of only `tool_result` items (also has `toolUseResult`). In one census: 5,227 of these vs 1,000 typed messages |
| Injected context | no | `isMeta: true` |
| Compaction summary | no | `isCompactSummary: true` |
| Subagent prompt | no | `isSidechain: true` (and in a `subagents/` file) |
| Background task finished | no | `origin.kind: "task-notification"`, `turnOrigin: "task_notification"` |
| Host-generated prompt | no | `turnOrigin` is `"host_synthetic"` or `"sdk"` |
| Typed message | **yes** | `origin.kind: "human"` / `turnOrigin: "human"` |

**Trap: don't filter on "text starts with `<`".** ccstory does, but typed messages
often start with `<`: pasted content (`<pasted_content …>`), `<bash-input>`, slash
commands (`<command-name>`), or a message the app prefixed with `<system-reminder>`.
When `origin`/`turnOrigin` exist, trust them. Only **older logs without those fields**
fall back to text: count plain text and `<command-name>`/`<bash-input>`/
`<pasted_content`, skip other tags (`<local-command-stdout>`, `<system-reminder>`,
`<task-notification>`).

**Trap: forked sessions copy their parent's history.** When a session is forked or
branched, the new file starts with copies of the parent's records, and the copies keep
the parent's `sessionId` (the file also gets a `derived-from` record). The parent's own
file still has them, so count a record only when its `sessionId` matches the file name.
Without this, each fork re-uploads every message typed before it: in one census of 54
files, 607 of 1,263 typed-message records were such copies, and no copy's parent file
was missing (C6, #36).

**cwd:** the first record with a string `cwd`. Very old transcripts have none; skip them.

**Content** can be a string, or a list of `{type: text | image | tool_result}` items.

## Codex

**Where:** `~/.codex/sessions/YYYY/MM/DD/rollout-<time>-<id>.jsonl`, plus
`~/.codex/archived_sessions/`. Records: `{timestamp, type, payload}`.

**Trap: compressed rollouts.** Codex compresses rollouts after about 10 days to
`.jsonl.zst`, in both folders. The server accepts intervals up to 14 days old, so
days 10–14 only exist compressed. Python 3.14+ reads them (`compression.zstd`); older
Pythons skip them and the dry run says how many were skipped.

**First record** is `session_meta`: `payload.id` (session id), `payload.cwd`,
`payload.source`, `payload.thread_source`, `payload.originator`.

**Skip non-human threads** (in one census, 37 of 55 threads were not the user's own):

- `thread_source` is `"subagent"` or `"guardian_review"` (anything but `"user"`;
  missing on older/CLI files, which is fine)
- `source` is a **dict** like `{"subagent": {...}}` (it's a plain string such as
  `"vscode"` or `"cli"` for user threads), so check the type, not just the text
- `parent_thread_id` is set (older child threads)

**Human messages, two formats:**

| Format | Typed message | Seen in |
|---|---|---|
| Codex Desktop | `event_msg` with `payload.type: "item_completed"` and `payload.item.type: "UserMessage"` | every Desktop rollout, Jun–Dec 2026 |
| Codex CLI | `event_msg` with `payload.type: "user_message"` | ccstory's docs; none in the Desktop census |

Read both. In Desktop rollouts each `task_started` with
`turn_attribution.turn_trigger: "composer"` (or `"edit_user_message"`) is followed
within ~2 s by one `UserMessage`; automatic turns (`"goal"`, `"guardian_review"`) have
none, which is what we want.

**Trap: `response_item` with `role: "user"` is not the human.** These carry injected
harness text (instructions, environment context). In the census every one had
`metadata.client_authored: false`.

**Resumed sessions** copy earlier history into the new file, so the same timestamps
can appear twice. `sessionize` merges duplicates, and the server upsert absorbs repeats.

## Antigravity

From a key-only read of 3 IDE conversations (Dec 2026, 1,244 lines; `docs/antigravity.md`).
Undocumented, no stability promise: the parser fails closed.

```
~/.gemini/antigravity/brain/<conversation id>/.system_generated/logs/transcript_full.jsonl      App
~/.gemini/antigravity-ide/brain/<conversation id>/.system_generated/logs/transcript_full.jsonl  IDE
~/.gemini/antigravity-cli/brain/<conversation id>/.system_generated/logs/transcript_full.jsonl  CLI
```

**Read `transcript_full.jsonl` only.** It has every step of `transcript.jsonl` plus the
arguments of the agent's tool calls, the only place a path appears. Never the
`conversations/*.pb` files (undocumented Protobuf, reported encrypted).

**Records:** `{step_index, created_at, type, source, status, content?, tool_calls?, thinking?}`.
`created_at` is ISO UTC with `Z` and no fraction. `status` is `DONE`, or `RUNNING` while a
step is still open (a live conversation grows; API.md §3 extends it).

**Human:** `type == "USER_INPUT"` **and** `source == "USER_EXPLICIT"`, both required.
Everything else is `MODEL` or `SYSTEM` (`PLANNER_RESPONSE`, `CODE_ACTION`, `VIEW_FILE`,
`RUN_COMMAND`, …).

**No workspace field.** The folder comes from tool calls, `tool_calls: [{name, args}]`:

| `args` key | Holds | Use |
|---|---|---|
| `Cwd`, `DirectoryPath`, `SearchPath` | a folder | as is |
| `AbsolutePath`, `TargetFile` | a file | its folder |
| `CodeContent`, `ReplacementContent`, `TargetContent`, … | text the agent wrote, sometimes with paths in it | **never read** |

Traps:
- The agent's own plans and artifacts are files under `~/.gemini/…/brain/<id>/`, often
  the most-written path in a conversation. Any path with a `.gemini` part is skipped.
- `args` is a JSON object in current builds, a JSON string in some; take both.
- A file the agent created and later deleted has no folder on disk any more, so git
  can't read its remotes.

**cwd:** the folder named most often, preferring one that still exists; ties go to the
one seen first. All of a repo's folders give the same remotes, so the exact subfolder
doesn't matter. A conversation with no usable path (a pure chat) is skipped, like any
unmatched session. Paths never leave the machine (rule 1).

**Session ID** (only its hash is sent): the `<conversation id>` folder name.

## Both

- **Malformed lines happen** (a line cut off mid-write while the agent is running).
  Skip the line, keep the file.
- **Worktrees:** `cwd` may be a git worktree, whose `.git` is a *file*
  (`gitdir: <repo>/.git/worktrees/<name>`). Use `git -C <cwd> remote -v`: git resolves
  worktrees itself, and the remotes are the main repo's (API.md §5).
- Timestamps are ISO-8601 UTC with `Z`.
