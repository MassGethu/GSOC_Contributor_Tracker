"""Write the companion's test fixtures (C1). Run from the repo root:

    python fixtures/make_fixtures.py

The files are **synthetic**: the record shapes, field names and quirks come from real
Claude Code and Codex logs (see docs/formats.md), but every message, path, ID and
timestamp here is made up. No real session content is ever committed (CONTRIBUTING.md).

Each scenario's expected result lives in fixtures/expected.json, so the parser tests
(C2) can check "these are the human timestamps" without re-deriving them.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPO_CWD = "/home/asha/code/kolibri"           # a checkout of the student's fork
WORKTREE_CWD = "/home/asha/code/kolibri-wt/fix-login"


def write_jsonl(path: Path, records: list, bad_lines: tuple[str, ...] = ()) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [json.dumps(r, separators=(",", ":")) for r in records] + list(bad_lines)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def ts(hms: str, day: str = "2026-12-02") -> str:
    return f"{day}T{hms}.000Z"


# --- Claude Code --------------------------------------------------------------------------
# ~/.claude/projects/<cwd with / and . replaced by ->/<session id>.jsonl

def cc_user(t, text, **extra):
    return {"type": "user", "timestamp": ts(t), "cwd": REPO_CWD, "sessionId": "cc-main",
            "userType": "external", "isSidechain": False, "uuid": f"u-{t}",
            "message": {"role": "user", "content": text}, **extra}


def cc_tool_result(t):
    return {"type": "user", "timestamp": ts(t), "cwd": REPO_CWD, "sessionId": "cc-main",
            "userType": "external", "isSidechain": False, "uuid": f"tr-{t}",
            "toolUseResult": {"stdout": "(redacted)"},
            "message": {"role": "user", "content": [
                {"type": "tool_result", "tool_use_id": "toolu_x", "content": "(redacted)"}]}}


def cc_assistant(t):
    return {"type": "assistant", "timestamp": ts(t), "cwd": REPO_CWD, "sessionId": "cc-main",
            "isSidechain": False, "uuid": f"a-{t}",
            "message": {"role": "assistant", "content": [{"type": "text", "text": "(redacted)"}]}}


HUMAN = {"origin": {"kind": "human"}, "promptSource": "sdk", "turnOrigin": "human"}

claude_main = [
    {"type": "mode", "mode": "default"},                           # no timestamp, no cwd
    {"type": "file-history-snapshot", "snapshot": {}},
    cc_user("10:00:00", "Fix the failing login test", **HUMAN),
    cc_assistant("10:00:20"),
    cc_tool_result("10:01:00"),                                    # looks like a user msg
    cc_tool_result("10:02:00"),
    cc_user("10:03:00", "Also run the linter", **HUMAN),
    cc_user("10:03:00", "Caveat: injected context", isMeta=True),  # meta: not typed
    cc_assistant("10:15:00"),                                      # agent kept working
    cc_tool_result("10:16:00"),
    # Pasted text and reminders start with "<" but ARE human (origin says so).
    cc_user("10:20:00", "<pasted_content id=\"p1\">(redacted)</pasted_content> look", **HUMAN),
    cc_user("10:21:00", [{"type": "text", "text": "and this screenshot"},
                         {"type": "image", "source": {"type": "base64", "data": ""}}], **HUMAN),
    # Background task finished: arrives as a user record, but nobody typed it.
    cc_user("10:40:00", "<task-notification>(redacted)</task-notification>",
            origin={"kind": "task-notification"}, promptSource="system",
            turnOrigin="task_notification"),
    cc_user("10:41:00", "Summary of the conversation so far", isCompactSummary=True, **HUMAN),
    cc_user("10:42:00", "(redacted)", origin=None, promptSource="sdk", turnOrigin="host_synthetic"),
]
claude_subagent = [
    {**cc_user("10:05:00", "Search the repo for login handlers", **HUMAN), "isSidechain": True},
    {**cc_user("10:06:00", "Keep going", **HUMAN), "isSidechain": True},
]
# Older Claude Code versions: no origin/turnOrigin fields at all.
claude_legacy = [
    {**cc_user("11:00:00", "What does this module do?"), "sessionId": "cc-legacy"},
    {**cc_user("11:01:00", "<local-command-stdout>(redacted)</local-command-stdout>"),
     "sessionId": "cc-legacy"},
    {**cc_user("11:02:00", "<command-name>/review</command-name>"), "sessionId": "cc-legacy"},
    {**cc_tool_result("11:02:30"), "sessionId": "cc-legacy"},
    {**cc_user("11:04:00", "<system-reminder>(redacted)</system-reminder>"),
     "sessionId": "cc-legacy"},
]
claude_nocwd = [{k: v for k, v in cc_user("12:00:00", "hello", **HUMAN).items() if k != "cwd"}]
# A forked (or branched) session: Claude Code copies the parent's history into the new
# file, and the copies keep the parent's sessionId. The parent's own file still holds
# them, so only records with this file's sessionId are this session's typing.
claude_fork = [
    {"type": "derived-from", "v": 1, "sessionId": "cc-fork", "sessions": ["cc-main"]},
    cc_user("10:00:00", "Fix the failing login test", **HUMAN),         # copied from cc-main
    cc_assistant("10:00:20"),
    cc_user("10:03:00", "Also run the linter", **HUMAN),                # copied from cc-main
    {**cc_user("13:00:00", "Try a different approach", **HUMAN), "sessionId": "cc-fork"},
    {**cc_assistant("13:00:30"), "sessionId": "cc-fork"},
    {**cc_user("13:04:00", "Looks good", **HUMAN), "sessionId": "cc-fork"},
]

PROJECT = ROOT / "claude_code" / "projects" / "-home-asha-code-kolibri"
write_jsonl(PROJECT / "cc-main.jsonl", claude_main,
            bad_lines=('{"type": "user", "timestamp": "2026-12-02T10:', "not json at all"))
write_jsonl(PROJECT / "cc-main" / "subagents" / "agent-a1.jsonl", claude_subagent)
write_jsonl(PROJECT / "cc-legacy.jsonl", claude_legacy)
write_jsonl(PROJECT / "cc-fork.jsonl", claude_fork)
write_jsonl(ROOT / "claude_code" / "projects" / "-home-asha-old" / "cc-nocwd.jsonl", claude_nocwd)


# --- Codex ----------------------------------------------------------------------------------
# ~/.codex/sessions/YYYY/MM/DD/rollout-<time>-<id>.jsonl (+ .jsonl.zst after ~10 days,
# + ~/.codex/archived_sessions/). Records: {"timestamp", "type", "payload"}.

def cx(t, type_, payload, day="2026-12-02"):
    return {"timestamp": ts(t, day), "type": type_, "payload": payload}


def cx_meta(session_id, cwd, thread_source="user", source="vscode", day="2026-12-02", **extra):
    return cx("09:00:00", "session_meta", {"id": session_id, "session_id": session_id,
              "timestamp": ts("09:00:00", day), "cwd": cwd, "originator": "Codex Desktop",
              "source": source, "thread_source": thread_source, **extra}, day)


def cx_task(t, trigger, day="2026-12-02"):
    return cx(t, "event_msg", {"type": "task_started", "turn_id": f"t-{t}",
                               "turn_attribution": {"turn_trigger": trigger}}, day)


def cx_user_item(t, day="2026-12-02"):   # Codex Desktop: once per typed turn
    return cx(t, "event_msg", {"type": "item_completed", "turn_id": f"t-{t}",
                               "item": {"type": "UserMessage", "id": f"i-{t}", "content": []}},
              day)


def cx_injected_user(t):      # harness text the model sees as role=user. NOT typed.
    return cx(t, "response_item", {"type": "message", "role": "user",
                                   "content": [{"type": "input_text", "text": "(redacted)"}]})


def cx_tool(t):
    return cx(t, "response_item", {"type": "function_call", "name": "shell", "arguments": "{}",
                                   "call_id": f"c-{t}"})


codex_desktop = [
    cx_meta("cx-desktop", WORKTREE_CWD),
    cx_task("09:00:00", "composer"), cx_injected_user("09:00:01"), cx_user_item("09:00:02"),
    cx_tool("09:01:00"), cx_tool("09:20:00"),                       # 20 min of agent work
    cx_task("09:10:00", "composer"), cx_user_item("09:10:00"),
    cx_task("09:40:00", "goal"), cx_injected_user("09:40:00"),      # automatic continuation
    cx_tool("09:41:00"),
    cx("09:50:00", "event_msg", {"type": "task_complete"}),
]
# Codex CLI format (and what ccstory documents): explicit user_message events.
codex_cli = [
    cx_meta("cx-cli", REPO_CWD, thread_source=None, source="cli"),
    cx_injected_user("12:00:00"),
    cx("12:00:01", "event_msg", {"type": "user_message", "message": "(redacted)"}),
    cx_tool("12:01:00"),
    cx("12:03:00", "event_msg", {"type": "user_message", "message": "(redacted)"}),
    cx("12:03:01", "event_msg", {"type": "agent_message", "message": "(redacted)"}),
]
codex_subagent = [
    cx_meta("cx-sub", REPO_CWD, thread_source="subagent",
            source={"subagent": {"thread_spawn": {"parent_thread_id": "cx-desktop"}}}),
    cx_task("09:05:00", "composer"), cx_user_item("09:05:00"),
]
codex_guardian = [
    cx_meta("cx-guard", REPO_CWD, thread_source="guardian_review",
            source={"subagent": {"other": "guardian"}}),
    cx_task("09:06:00", "guardian_review"), cx_user_item("09:06:00"),
]
codex_old_child = [   # older child threads only carry parent_thread_id
    cx_meta("cx-child", REPO_CWD, thread_source=None, source="cli", parent_thread_id="cx-cli"),
    cx("12:05:00", "event_msg", {"type": "user_message", "message": "(redacted)"}),
]
codex_archived = [
    cx_meta("cx-archived", REPO_CWD, day="2026-11-25"),
    cx_task("08:00:00", "composer", "2026-11-25"), cx_user_item("08:00:00", "2026-11-25"),
]
codex_compressed = [
    cx_meta("cx-zst", REPO_CWD, day="2026-11-22"),
    cx_task("07:00:00", "composer", "2026-11-22"), cx_user_item("07:00:00", "2026-11-22"),
    cx_task("07:02:00", "composer", "2026-11-22"), cx_user_item("07:02:00", "2026-11-22"),
]

DAY = ROOT / "codex" / "sessions" / "2026" / "12" / "02"
write_jsonl(DAY / "rollout-2026-12-02T09-00-00-cx-desktop.jsonl", codex_desktop,
            bad_lines=("{oops",))
write_jsonl(DAY / "rollout-2026-12-02T12-00-00-cx-cli.jsonl", codex_cli)
write_jsonl(DAY / "rollout-2026-12-02T09-05-00-cx-sub.jsonl", codex_subagent)
write_jsonl(DAY / "rollout-2026-12-02T09-06-00-cx-guard.jsonl", codex_guardian)
write_jsonl(DAY / "rollout-2026-12-02T12-05-00-cx-child.jsonl", codex_old_child)
write_jsonl(ROOT / "codex" / "archived_sessions" / "rollout-2026-11-25T08-00-00-cx-archived.jsonl",
            codex_archived)

# Compressed rollout. Needs zstd: Python 3.14+ stdlib, else the `zstd` CLI.
zst_path = ROOT / "codex" / "sessions" / "2026" / "11" / "22" / "rollout-2026-11-22T07-00-00-cx-zst.jsonl.zst"
zst_path.parent.mkdir(parents=True, exist_ok=True)
raw = ("\n".join(json.dumps(r, separators=(",", ":")) for r in codex_compressed) + "\n").encode()
try:
    from compression import zstd   # Python 3.14+
    zst_path.write_bytes(zstd.compress(raw))
except ImportError:
    import subprocess
    subprocess.run(["zstd", "-q", "-f", "-o", str(zst_path)], input=raw, check=True)


# --- Antigravity ----------------------------------------------------------------------------
# ~/.gemini/antigravity{,-ide,-cli}/brain/<conversation id>/.system_generated/logs/
#   transcript.jsonl        steps, no paths       <- never read
#   transcript_full.jsonl   same steps + tool-call arguments with absolute paths  <- read
# Records: {"step_index", "created_at" (…Z, no fraction), "type", "source", "status",
#           "content"?, "tool_calls"? [{"name", "args": {…}}]}  (docs/formats.md)

AG_PLAN = "/home/asha/.gemini/antigravity-ide/brain/ag-main/implementation_plan.md"
KOLIBRI_CORE = REPO_CWD + "/kolibri/core/auth"


def ag_step(i, t, type_, source, tool_calls=None, status="DONE", content="(redacted)"):
    record = {"step_index": i, "created_at": f"2026-12-02T{t}Z", "type": type_,
              "source": source, "status": status, "content": content}
    if tool_calls is not None:
        record["tool_calls"] = tool_calls
    return record


def ag_call(name, **args):
    return {"name": name, "args": {"toolAction": "(redacted)", "toolSummary": "(redacted)", **args}}


def ag_user(i, t):
    return ag_step(i, t, "USER_INPUT", "USER_EXPLICIT")


ag_main = [
    ag_user(0, "06:00:00"),
    ag_step(1, "06:00:05", "PLANNER_RESPONSE", "MODEL", [
        # The agent's own plan, in Antigravity's folder: written often, never the workspace.
        ag_call("write_to_file", TargetFile=AG_PLAN, CodeContent="(redacted)"),
        ag_call("write_to_file", TargetFile=AG_PLAN, CodeContent="(redacted)"),
        ag_call("write_to_file", TargetFile=AG_PLAN, CodeContent="(redacted)"),
    ]),
    ag_step(2, "06:00:20", "VIEW_FILE", "MODEL", [
        ag_call("view_file", AbsolutePath=KOLIBRI_CORE + "/api.py", StartLine=1, EndLine=40),
    ]),
    ag_step(3, "06:01:00", "CODE_ACTION", "MODEL", [
        ag_call("replace_file_content", TargetFile=KOLIBRI_CORE + "/api.py",
                # Paths inside text the agent wrote are content: never read.
                ReplacementContent="/home/asha/code/other/a.py /home/asha/code/other/b.py",
                TargetContent="/home/asha/code/other/c.py"),
    ]),
    ag_step(4, "06:01:30", "RUN_COMMAND", "MODEL", [
        ag_call("run_command", CommandLine="(redacted)", Cwd=REPO_CWD),
    ]),
    ag_step(5, "06:02:00", "EPHEMERAL_MESSAGE", "SYSTEM"),          # harness, not typed
    ag_user(6, "06:03:00"),
    ag_step(7, "06:20:00", "PLANNER_RESPONSE", "MODEL"),           # agent kept working
    {**ag_user(8, "06:21:00"), "source": "SYSTEM"},                # USER_INPUT, not explicit
    {**ag_user(9, "06:30:00"), "status": "RUNNING"},               # typed; step still open
]
# Pure chat: typed messages, but no tool call names a folder. Nothing to match a repo on.
ag_chat = [ag_user(0, "07:00:00"), ag_step(1, "07:00:10", "PLANNER_RESPONSE", "MODEL"),
           ag_user(2, "07:02:00")]
# Arguments stored as a JSON string (older builds); paths in a git worktree.
ag_cli = [
    ag_user(0, "07:30:00"),
    ag_step(1, "07:30:05", "RUN_COMMAND", "MODEL", [
        {"name": "run_command", "args": json.dumps({"CommandLine": "(redacted)",
                                                    "Cwd": WORKTREE_CWD})},
    ]),
    ag_user(2, "07:34:00"),
]


def strip_tool_calls(records):
    return [{k: v for k, v in r.items() if k != "tool_calls"} for r in records]


def write_ag(surface, conversation, records, full=True, bad_lines=()):
    logs = ROOT / "antigravity" / surface / "brain" / conversation / ".system_generated" / "logs"
    write_jsonl(logs / "transcript.jsonl", strip_tool_calls(records))
    if full:
        write_jsonl(logs / "transcript_full.jsonl", records, bad_lines=bad_lines)


write_ag("antigravity-ide", "ag-main", ag_main, bad_lines=('{"step_index": 10, "created_',))
(ROOT / "antigravity" / "antigravity-ide" / "conversations").mkdir(parents=True, exist_ok=True)
(ROOT / "antigravity" / "antigravity-ide" / "conversations" / "ag-main.pb").write_bytes(
    b"\x0a\x00not-read")                                           # the .pb route: ignored
write_ag("antigravity", "ag-chat", ag_chat)
write_ag("antigravity-cli", "ag-cli", ag_cli)
write_ag("antigravity-ide", "ag-old", ag_chat, full=False)         # no transcript_full


# --- What the parsers must produce ----------------------------------------------------------
expected = {
    "_comment": "Human (typed) message timestamps per session file; files listed as skipped "
                "must produce nothing. Regenerated by make_fixtures.py.",
    "claude_code": {
        "cc-main": {"cwd": REPO_CWD, "human": [ts("10:00:00"), ts("10:03:00"), ts("10:20:00"),
                                               ts("10:21:00")]},
        "cc-legacy": {"cwd": REPO_CWD, "human": [ts("11:00:00"), ts("11:02:00")]},
        "cc-fork": {"cwd": REPO_CWD, "human": [ts("13:00:00"), ts("13:04:00")]},
        "skipped": ["subagents/agent-a1.jsonl (subagent)", "cc-nocwd (no cwd)"],
    },
    "codex": {
        "cx-desktop": {"cwd": WORKTREE_CWD, "human": [ts("09:00:02"), ts("09:10:00")]},
        "cx-cli": {"cwd": REPO_CWD, "human": [ts("12:00:01"), ts("12:03:00")]},
        "cx-archived": {"cwd": REPO_CWD, "human": [ts("08:00:00", "2026-11-25")]},
        "cx-zst": {"cwd": REPO_CWD, "human": [ts("07:00:00", "2026-11-22"),
                                              ts("07:02:00", "2026-11-22")]},
        "skipped": ["cx-sub (subagent)", "cx-guard (guardian review)", "cx-child (parent_thread_id)"],
    },
    "antigravity": {
        # Most-used folder wins: auth/ (view + edit) beats the repo root (one command);
        # the plan file under ~/.gemini and paths inside written text don't count.
        "ag-main": {"cwd": KOLIBRI_CORE, "human": [ts("06:00:00"), ts("06:03:00"),
                                                   ts("06:30:00")]},
        "ag-cli": {"cwd": WORKTREE_CWD, "human": [ts("07:30:00"), ts("07:34:00")]},
        "skipped": ["ag-chat (no tool call names a folder)", "ag-old (no transcript_full.jsonl)"],
    },
}
(ROOT / "expected.json").write_text(json.dumps(expected, indent=2) + "\n", encoding="utf-8")
print("fixtures written to", ROOT)
