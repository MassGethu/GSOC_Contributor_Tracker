"""Codex session parser (C2). Format and traps: docs/formats.md, "Codex".

    ~/.codex/sessions/YYYY/MM/DD/rollout-*.jsonl[.zst]
    ~/.codex/archived_sessions/**/rollout-*.jsonl[.zst]
"""
from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

from .sessions import Session, parse_ts, read_records

SOURCE = "codex"


def default_root() -> Path:
    return Path.home() / ".codex"


def session_files(root: Path) -> Iterator[Path]:
    for folder in ("sessions", "archived_sessions"):
        base = root / folder
        if not base.is_dir():
            continue
        for pattern in ("rollout-*.jsonl", "rollout-*.jsonl.zst"):
            yield from sorted(base.rglob(pattern))


def is_user_thread(meta: dict) -> bool:
    """False for subagent, guardian-review and other non-human threads."""
    thread_source = meta.get("thread_source")
    if thread_source is not None and thread_source != "user":
        return False
    source = meta.get("source")
    if isinstance(source, dict) or (isinstance(source, str) and "subagent" in source):
        return False
    return not meta.get("parent_thread_id")


def is_human(record: dict) -> bool:
    if record.get("type") != "event_msg":
        return False
    payload = record.get("payload")
    if not isinstance(payload, dict):
        return False
    if payload.get("type") == "user_message":                          # Codex CLI
        return True
    item = payload.get("item")
    return (payload.get("type") == "item_completed"                    # Codex Desktop
            and isinstance(item, dict) and item.get("type") == "UserMessage")


def parse(path: Path) -> Session | None:
    """One rollout -> Session, or None if it isn't the human's own thread or has no
    session_meta / cwd. Raises CompressedUnsupported for .zst on old Pythons."""
    meta = None
    human = []
    for record in read_records(path):
        payload = record.get("payload")
        if meta is None and record.get("type") == "session_meta" and isinstance(payload, dict):
            meta = payload
            if not is_user_thread(meta):
                return None
            continue
        if is_human(record):
            ts = parse_ts(record.get("timestamp"))
            if ts is not None:
                human.append(ts)
    if meta is None or not isinstance(meta.get("cwd"), str) or not meta["cwd"]:
        return None
    session_id = meta.get("id") or meta.get("session_id")
    if not isinstance(session_id, str) or not session_id:
        return None
    return Session(source=SOURCE, session_id=session_id, cwd=meta["cwd"], path=path,
                   human=human)
