"""Antigravity conversation parser (v1.1). Format and traps: docs/formats.md, "Antigravity";
why this file and not the .pb ones: docs/antigravity.md.

    ~/.gemini/antigravity*/brain/<conversation id>/.system_generated/logs/transcript_full.jsonl

`antigravity` is the App, `antigravity-ide` the IDE, `antigravity-cli` the CLI; all three
write the same layout. `transcript_full.jsonl` has the same user messages as
`transcript.jsonl` plus the agent's tool calls, which are the only place a workspace path
appears. The format has no stability promise, so this fails closed: anything unexpected
is skipped, and a conversation with no usable path is never sent.
"""
from __future__ import annotations

import json
import os
import re
from collections import Counter
from collections.abc import Callable, Iterator
from pathlib import Path, PurePath, PurePosixPath, PureWindowsPath
from urllib.parse import unquote, urlparse

from .sessions import Session, parse_ts, read_records

SOURCE = "antigravity"
TRANSCRIPT = "transcript_full.jsonl"

# Tool-call arguments that name a folder, or a file whose folder we want. Only these are
# read; content fields (CodeContent, ReplacementContent, …) can hold paths too, but they
# are text the agent wrote and are never looked at.
_DIR_KEYS = ("Cwd", "DirectoryPath", "SearchPath")
_FILE_KEYS = ("AbsolutePath", "TargetFile")
_WIN_DRIVE = re.compile(r"^/[A-Za-z]:")


def default_root() -> Path:
    return Path.home() / ".gemini"


def session_files(root: Path) -> Iterator[Path]:
    if not root.is_dir():
        return
    yield from sorted(root.glob(f"antigravity*/brain/*/.system_generated/logs/{TRANSCRIPT}"))


def conversation_id(path: Path) -> str:
    """brain/<conversation id>/.system_generated/logs/transcript_full.jsonl"""
    return path.parents[2].name


def is_human(record: dict) -> bool:
    """Only messages the person typed. Both fields must agree (fail closed)."""
    return record.get("type") == "USER_INPUT" and record.get("source") == "USER_EXPLICIT"


def _as_path(value) -> PurePath | None:
    """An absolute path, kept in its own flavour (POSIX or Windows) whatever OS this runs
    on, so `str()` gives back the same spelling git will be handed. Relative paths and
    anything else: None."""
    if not isinstance(value, str) or not value:
        return None
    if value.startswith("file://"):
        value = unquote(urlparse(value).path)            # file:///C:/x -> /C:/x
        if _WIN_DRIVE.match(value):
            value = value[1:]
    for flavour in (PurePosixPath, PureWindowsPath):
        path = flavour(value)
        if path.is_absolute():
            return path
    return None


def _args(call) -> dict:
    if not isinstance(call, dict):
        return {}
    args = call.get("args")
    if isinstance(args, str):                 # some versions store args as a JSON string
        try:
            args = json.loads(args)
        except ValueError:
            return {}
    return args if isinstance(args, dict) else {}


def tool_call_dirs(record: dict) -> Iterator[PurePath]:
    """Folders this record's tool calls worked in. Antigravity's own files (its plans and
    artifacts under ~/.gemini) are not the student's workspace and are skipped."""
    calls = record.get("tool_calls")
    if not isinstance(calls, list):
        return
    for call in calls:
        args = _args(call)
        for key in _DIR_KEYS + _FILE_KEYS:
            path = _as_path(args.get(key))
            if path is None or ".gemini" in path.parts:
                continue
            yield path if key in _DIR_KEYS else path.parent


def pick_cwd(dirs: list[PurePath], is_dir: Callable[[str], bool] = os.path.isdir) -> str | None:
    """The folder the conversation worked in most, preferring folders that still exist
    (git can only read remotes from those). Ties go to the folder seen first."""
    if not dirs:
        return None
    counts = Counter(str(d) for d in dirs)
    ranked = sorted(counts, key=lambda d: -counts[d])     # stable: first seen wins ties
    return next((d for d in ranked if is_dir(d)), ranked[0])


def parse(path: Path) -> Session | None:
    """One conversation -> Session, or None if no tool call names a workspace folder
    (a pure chat that touched no files: nothing to match it to a repo with)."""
    dirs: list[PurePath] = []
    human = []
    for record in read_records(path):
        dirs.extend(tool_call_dirs(record))
        if is_human(record):
            ts = parse_ts(record.get("created_at"))
            if ts is not None:
                human.append(ts)
    cwd = pick_cwd(dirs)
    if cwd is None:
        return None
    return Session(source=SOURCE, session_id=conversation_id(path), cwd=cwd, path=path,
                   human=human)
