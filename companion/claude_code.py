"""Claude Code session parser (C2). Format and traps: docs/formats.md, "Claude Code".

    ~/.claude/projects/<encoded cwd>/<session id>.jsonl      <- read
    ~/.claude/projects/<encoded cwd>/<session>/subagents/…    <- skipped (agent prompts)
"""
from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

from .sessions import Session, parse_ts, read_records

SOURCE = "claude_code"

# Older logs have no origin fields; these tags start messages a human did type.
_HUMAN_TAGS = ("<command-name>", "<command-message>", "<bash-input>", "<pasted_content")


def default_root() -> Path:
    return Path.home() / ".claude" / "projects"


def session_files(root: Path) -> Iterator[Path]:
    """Top-level session files only: anything under a `subagents` folder is skipped."""
    if not root.is_dir():
        return
    for path in sorted(root.glob("*/*.jsonl")):
        if "subagents" not in path.parts:
            yield path


def _text_of(content) -> str | None:
    """The typed text of a user record, or None if it only carries tool results."""
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return None
    texts = [item.get("text", "") for item in content
             if isinstance(item, dict) and item.get("type") == "text"]
    has_other_human = any(isinstance(item, dict) and item.get("type") == "image"
                          for item in content)
    if texts:
        return texts[0]
    return "" if has_other_human else None


def is_human(record: dict) -> bool:
    if record.get("type") != "user":
        return False
    if record.get("isSidechain") or record.get("isMeta") or record.get("isCompactSummary"):
        return False
    message = record.get("message")
    if not isinstance(message, dict):
        return False
    text = _text_of(message.get("content"))
    if text is None:                          # tool_result only
        return False

    # Newer logs say who sent it. Trust that over the text.
    origin = record.get("origin")
    if isinstance(origin, dict) and "kind" in origin:
        return origin["kind"] == "human"
    if "turnOrigin" in record:
        return record["turnOrigin"] == "human"

    # Older logs: harness tags start with "<"; a few tags are things the human typed.
    stripped = text.lstrip()
    return not stripped.startswith("<") or stripped.startswith(_HUMAN_TAGS)


def parse(path: Path) -> Session | None:
    """One session file -> Session, or None if it has no cwd (very old logs).

    A forked session's file starts with copies of its parent's history, and the copies
    keep the parent's `sessionId`. The parent's own file holds them too, so only records
    with this file's session ID count here; otherwise every fork re-uploads the parent.
    """
    cwd = None
    human = []
    for record in read_records(path):
        if cwd is None and isinstance(record.get("cwd"), str) and record["cwd"]:
            cwd = record["cwd"]
        if record.get("sessionId", path.stem) != path.stem:
            continue
        if is_human(record):
            ts = parse_ts(record.get("timestamp"))
            if ts is not None:
                human.append(ts)
    if cwd is None:
        return None
    return Session(source=SOURCE, session_id=path.stem, cwd=cwd, path=path, human=human)
