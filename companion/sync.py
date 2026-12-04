"""Scan agent logs and build the exact upload requests (C3).

`plan()` does all the work and touches nothing: `gsoc-tracker sync --dry-run` prints
its payloads, and `sync` sends the same payloads. So what the dry run shows is, byte
for byte, what would be uploaded.

Incremental: a file is re-read only if it changed since the last successful upload.
A grown file is re-sessionized **whole**, so its blocks keep the same `start` and the
server extends them instead of storing overlapping copies (API.md §3).
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import __version__, antigravity, claude_code, codex
from .repos import git_remotes, match_repo
from .sessions import CompressedUnsupported
from .storage import file_signature

UTC = timezone.utc                    # datetime.UTC needs Python 3.11
MAX_PER_REQUEST = 500                 # API.md §3
MAX_AGE = timedelta(days=14)          # the server rejects anything older...
AGE_MARGIN = timedelta(minutes=10)    # ...so stay clear of the edge
PARSERS = (claude_code, codex, antigravity)


@dataclass
class Plan:
    payloads: list[dict] = field(default_factory=list)
    done_files: dict[str, list] = field(default_factory=dict)   # path -> signature
    sessions: int = 0                 # matched to a registered repo
    unmatched: int = 0                # ran somewhere else: ignored, never sent
    unchanged: int = 0
    too_old: int = 0                  # intervals past the 14-day window
    compressed_skipped: int = 0       # .zst on a Python without zstd


def _iso(ts: datetime) -> str:
    return ts.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def repos_key(registered: list[str], github_username: str) -> str:
    """Scan state is only valid for one repo list: register a new repo and every
    file is looked at again, so past sessions in it are picked up."""
    return github_username.lower() + "|" + ",".join(sorted(r.lower() for r in registered))


def plan(registered: list[str], github_username: str, state: dict,
         roots: dict | None = None, now: datetime | None = None) -> Plan:
    now = now or datetime.now(UTC)
    roots = roots or {parser: parser.default_root() for parser in PARSERS}
    known = state["files"] if state.get("repos_key") == repos_key(registered, github_username) else {}
    oldest = now - MAX_AGE + AGE_MARGIN
    result = Plan()
    grouped: dict[tuple[str, str], list[dict]] = defaultdict(list)

    for parser, root in roots.items():
        for path in parser.session_files(Path(root)):
            key = str(path)
            try:
                signature = file_signature(path)
            except OSError:
                continue
            if known.get(key) == signature:
                result.unchanged += 1
                continue
            if datetime.fromtimestamp(signature[1] / 1e9, UTC) < oldest:
                continue        # untouched for 14 days: nothing the server would accept
            try:
                session = parser.parse(path)
            except CompressedUnsupported:
                result.compressed_skipped += 1
                continue
            except OSError:
                continue
            result.done_files[key] = signature
            if session is None or not session.human:
                continue
            repo = match_repo(git_remotes(session.cwd), registered, github_username)
            if repo is None:
                result.unmatched += 1
                continue
            result.sessions += 1
            for start, end in session.intervals():
                if start < oldest:
                    result.too_old += 1
                    continue
                grouped[(session.source, repo)].append(
                    {"start": _iso(start), "end": _iso(end), "kind": "human", "ref": session.ref})

    for (source, repo), intervals in sorted(grouped.items()):
        intervals.sort(key=lambda i: (i["start"], i["ref"]))
        for i in range(0, len(intervals), MAX_PER_REQUEST):
            result.payloads.append({
                "client": {"name": "companion", "version": __version__},
                "source": source,
                "repo": repo,
                "intervals": intervals[i:i + MAX_PER_REQUEST],
            })
    return result
