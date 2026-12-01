"""Which registered repo a session belongs to (C3, API.md §5).

Students work from forks, so `origin` is usually *their* fork. A session counts for
registered repo `U/N` when any remote of its cwd is `U/N`, or is `<github username>/N`.
No match: the session is ignored on this machine and never sent.
"""
from __future__ import annotations

import re
import subprocess
from functools import lru_cache

# git@github.com:owner/name(.git) · https://github.com/owner/name(.git) · ssh://git@github.com/…
_REMOTE_RE = re.compile(
    r"^(?:[a-z+]+://)?(?:[^@/]+@)?github\.com[:/]+(?P<owner>[^/\s]+)/(?P<name>[^/\s]+?)(?:\.git)?/?$",
    re.IGNORECASE)


def normalise_remote(url: str) -> str | None:
    """GitHub remote URL -> "owner/name" (lower-case), or None for anything else."""
    match = _REMOTE_RE.match(url.strip())
    if not match:
        return None
    return f"{match['owner']}/{match['name']}".lower()


@lru_cache(maxsize=512)
def git_remotes(cwd: str) -> frozenset[str]:
    """All GitHub remotes of the repo containing `cwd`, normalised. Works in git
    worktrees too (git resolves them). Empty if cwd is gone or isn't a repo."""
    try:
        result = subprocess.run(["git", "-C", cwd, "remote", "-v"], capture_output=True,
                                text=True, timeout=10, check=False)
    except (OSError, subprocess.SubprocessError):
        return frozenset()
    if result.returncode != 0:
        return frozenset()
    remotes = set()
    for line in result.stdout.splitlines():
        parts = line.split()
        if len(parts) >= 2:
            name = normalise_remote(parts[1])
            if name:
                remotes.add(name)
    return frozenset(remotes)


def match_repo(remotes: frozenset[str] | set[str], registered: list[str],
               github_username: str) -> str | None:
    """The registered repo (as the server spelled it) these remotes belong to."""
    user = github_username.lower()
    for full_name in registered:
        owner, _, name = full_name.lower().partition("/")
        if f"{owner}/{name}" in remotes or f"{user}/{name}" in remotes:
            return full_name
    return None
