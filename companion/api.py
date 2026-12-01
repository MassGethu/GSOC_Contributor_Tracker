"""The two server calls the companion makes (docs/API.md §3). Standard library only,
so `pipx install` pulls in nothing else."""
from __future__ import annotations

import json
import urllib.error
import urllib.request

from . import __version__

TIMEOUT = 30


class ApiError(Exception):
    def __init__(self, status: int | None, message: str):
        super().__init__(message)
        self.status = status


class Client:
    def __init__(self, server: str, token: str):
        self.server = server.rstrip("/")
        self.token = token

    def _request(self, method: str, path: str, body: dict | None = None) -> dict:
        data = json.dumps(body).encode() if body is not None else None
        request = urllib.request.Request(
            self.server + path, data=data, method=method,
            headers={"Authorization": f"Token {self.token}", "Accept": "application/json",
                     "Content-Type": "application/json",
                     "User-Agent": f"gsoc-tracker-companion/{__version__}"})
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
                raw = response.read()
        except urllib.error.HTTPError as exc:
            detail = exc.read()[:500].decode("utf-8", "replace")
            raise ApiError(exc.code, f"{method} {path} -> HTTP {exc.code}: {detail}") from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise ApiError(None, f"{method} {path} failed: {exc}") from exc
        try:
            return json.loads(raw) if raw else {}
        except ValueError as exc:
            raise ApiError(None, f"{method} {path}: response wasn't JSON") from exc

    def me_repos(self) -> dict:
        """{"github_username": ..., "repos": [{"full_name": ..., ...}]}"""
        return self._request("GET", "/api/v1/me/repos/")

    def ingest(self, payload: dict) -> dict:
        return self._request("POST", "/api/v1/ingest/", payload)
