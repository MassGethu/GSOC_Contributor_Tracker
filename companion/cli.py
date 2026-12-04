"""`gsoc-tracker` command line (C3).

    gsoc-tracker login --server https://tracker.example.org     (asks for the token)
    gsoc-tracker sync --dry-run      print exactly what would be sent; send nothing
    gsoc-tracker sync --dry-run --all   ...for every session, not just new activity
    gsoc-tracker sync                upload new activity
    gsoc-tracker logout              forget the token on this machine
"""
from __future__ import annotations

import argparse
import getpass
import json
import sys
from datetime import datetime

from . import __version__, storage
from .api import ApiError, Client
from .sync import plan, repos_key


def _client(config: dict) -> Client | None:
    if not config.get("server") or not config.get("token"):
        print("Not logged in. Run: gsoc-tracker login --server <tracker URL>", file=sys.stderr)
        return None
    return Client(config["server"], config["token"])


def _explain(exc: ApiError, server: str) -> str:
    """What went wrong, in words a student can act on (docs/companion.md, Troubleshooting)."""
    if exc.status == 401:
        return ("That token wasn't accepted. Copy it again from the Token page, then run: "
                f"gsoc-tracker login --server {server}")
    if exc.status == 403:
        return "Accept the privacy page on the website first."
    if exc.status is None:
        return (f"Couldn't reach the tracker at {server}. Check your internet connection. "
                f"Nothing is lost: the next sync catches up.\n  ({exc})")
    return str(exc)


def cmd_login(args) -> int:
    server = (args.server or storage.load_config().get("server") or "").strip()
    if not server.startswith(("https://", "http://localhost", "http://127.0.0.1")):
        print("Give the tracker's https:// address with --server.", file=sys.stderr)
        return 2
    token = (args.token or getpass.getpass("Ingest token (from the website's Token page): ")).strip()
    if not token:
        print("No token given.", file=sys.stderr)
        return 2
    try:
        me = Client(server, token).me_repos()
    except ApiError as exc:
        print(_explain(exc, server), file=sys.stderr)
        return 1
    storage.save_config({"server": server, "token": token})
    repos = ", ".join(r["full_name"] for r in me.get("repos", [])) or "none yet"
    print(f"Logged in as {me.get('github_username')}. Registered repos: {repos}")
    return 0


def cmd_logout(args) -> int:
    config = storage.load_config()
    config.pop("token", None)
    storage.save_config(config)
    print("Token removed from this machine.")
    return 0


def _summary(result, dry_run: bool) -> str:
    count = sum(len(p["intervals"]) for p in result.payloads)
    if not result.payloads and not result.sessions and not result.unmatched:
        # Say so plainly: "0 session(s) in your GSoC repo" reads like a setup problem.
        if not result.unchanged:
            return ("No recent Codex, Claude Code or Antigravity sessions found (looked in "
                    "~/.codex, ~/.claude/projects and ~/.gemini/antigravity*). Nothing to send.")
        return f"Nothing new since the last sync ({result.unchanged} file(s) unchanged)."
    lines = [f"{result.sessions} session(s) in your GSoC repo -> {count} interval(s) "
             f"in {len(result.payloads)} request(s)" + (" [dry run: nothing sent]" if dry_run else ""),
             f"{result.unmatched} session(s) in other folders: ignored, never sent",
             f"{result.unchanged} file(s) unchanged since the last sync"]
    if result.too_old:
        lines.append(f"{result.too_old} interval(s) older than 14 days: dropped (the server "
                     "wouldn't accept them)")
    if result.compressed_skipped:
        lines.append(f"{result.compressed_skipped} compressed Codex file(s) skipped: the "
                     "zstandard package is missing. Run: pipx reinstall gsoc-tracker")
    return "\n".join(lines)


def cmd_sync(args) -> int:
    if not args.dry_run:
        # The hourly schedule appends every run to sync.log; this says when each ran.
        # flush: stdout to a file is buffered but stderr isn't, so without it an error
        # would land in the log above its own time line.
        now = datetime.now().astimezone()
        print(f"--- {now:%Y-%m-%d %H:%M %z} gsoc-tracker sync", flush=True)
    config = storage.load_config()
    client = _client(config)
    if client is None:
        return 2
    try:
        me = client.me_repos()
    except ApiError as exc:
        print(_explain(exc, client.server), file=sys.stderr)
        return 1
    registered = [r["full_name"] for r in me.get("repos", [])]
    username = me.get("github_username", "")
    if not registered:
        print("No GSoC repo registered yet: add one on the website first.", file=sys.stderr)
        return 1

    state = storage.load_state()
    if args.all:
        state = {"repos_key": None, "files": {}}
    result = plan(registered, username, state)

    if args.dry_run:
        for n, payload in enumerate(result.payloads, 1):
            print(f"# Request {n} of {len(result.payloads)}: POST /api/v1/ingest/")
            print(json.dumps(payload, indent=2))
        print(_summary(result, dry_run=True), file=sys.stderr)
        return 0

    totals = {"accepted": 0, "updated": 0, "duplicates": 0}
    for payload in result.payloads:
        try:
            response = client.ingest(payload)
        except ApiError as exc:
            # Nothing is marked done, so the next run re-sends everything (safe: the
            # server ignores intervals it already has).
            print(f"Upload failed, will retry next run: {_explain(exc, client.server)}",
                  file=sys.stderr)
            return 1
        for key in totals:
            totals[key] += int(response.get(key, 0) or 0)

    new_files = dict(state["files"]) if state.get("repos_key") == repos_key(registered, username) else {}
    new_files.update(result.done_files)
    storage.save_state({"repos_key": repos_key(registered, username), "files": new_files})
    print(_summary(result, dry_run=False))
    if result.payloads:
        print(f"Server: {totals['accepted']} new, {totals['updated']} extended, "
              f"{totals['duplicates']} already there.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="gsoc-tracker",
        description="Uploads when you worked with coding agents in your GSoC repo. "
                    "Timestamps only: never messages, prompts or file names.")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    login = sub.add_parser("login", help="save the tracker address and your ingest token")
    login.add_argument("--server", help="tracker address, e.g. https://tracker.example.org")
    login.add_argument("token", nargs="?", help="ingest token (leave out to be asked)")
    login.set_defaults(func=cmd_login)

    sync = sub.add_parser("sync", help="upload new activity")
    sync.add_argument("--dry-run", action="store_true",
                      help="print the exact JSON that would be sent, and send nothing")
    sync.add_argument("--all", action="store_true",
                      help="look at every session again, not only ones changed since the last sync")
    sync.set_defaults(func=cmd_sync)

    logout = sub.add_parser("logout", help="remove the token from this machine")
    logout.set_defaults(func=cmd_logout)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
