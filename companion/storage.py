"""Config and scan state on the student's machine (C3).

    ~/.gsoc-tracker/config.json   server URL + ingest token (owner-only permissions)
    ~/.gsoc-tracker/state.json    which session files were already uploaded

Set GSOC_TRACKER_HOME to use another folder (tests do).
"""
from __future__ import annotations

import json
import os
from pathlib import Path


def home() -> Path:
    return Path(os.environ.get("GSOC_TRACKER_HOME", Path.home() / ".gsoc-tracker"))


def _read(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _write(path: Path, data: dict, private: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")
    if private:
        os.chmod(tmp, 0o600)     # the token is a password; no-op on Windows
    os.replace(tmp, path)        # atomic: a crash never leaves half a file


def load_config() -> dict:
    return _read(home() / "config.json")


def save_config(config: dict) -> None:
    _write(home() / "config.json", config, private=True)


def load_state() -> dict:
    state = _read(home() / "state.json")
    files = state.get("files")
    return {"repos_key": state.get("repos_key"),
            "files": files if isinstance(files, dict) else {}}


def save_state(state: dict) -> None:
    _write(home() / "state.json", state)


def file_signature(path: Path) -> list:
    """Changes whenever the session file grows or is rewritten."""
    stat = path.stat()
    return [stat.st_size, stat.st_mtime_ns]
