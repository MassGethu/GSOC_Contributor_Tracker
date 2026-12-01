"""Thin client for the Hackatime API (B4).

Only what the tracker needs: the OAuth code exchange, token revocation, and a
student's own heartbeats for a time window. Endpoints are from
hackatime.hackclub.com/openapi.json:

    POST /oauth/token                 authorization code (+ PKCE) -> access token
    POST /oauth/revoke                best effort, on disconnect / delete
    GET  /api/v1/my/heartbeats        needs the "read" scope; whole window, no paging

Every call has a timeout, and every failure becomes a HackatimeError so callers
never see a raw `requests` exception.
"""
from __future__ import annotations

import base64
import hashlib
import logging
import secrets
from datetime import UTC, datetime
from urllib.parse import urlencode

import requests
from django.conf import settings

log = logging.getLogger(__name__)

TIMEOUT = 20          # seconds; a day of heartbeats is one response
SCOPE = "read"        # read the student's own coding activity, nothing else


class HackatimeError(Exception):
    """Hackatime was unreachable or answered with something we can't use."""


class HackatimeAuthError(HackatimeError):
    """The token was rejected (revoked, or the student deleted the app)."""


def _url(path: str) -> str:
    return settings.HACKATIME_BASE_URL.rstrip("/") + path


def is_configured() -> bool:
    return bool(settings.HACKATIME_OAUTH_CLIENT_ID and settings.HACKATIME_OAUTH_CLIENT_SECRET)


# --- OAuth ------------------------------------------------------------------------

def pkce_challenge(verifier: str) -> str:
    """S256 code challenge: BASE64URL(SHA256(verifier)) without padding (RFC 7636)."""
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def new_pkce_pair() -> tuple[str, str]:
    """(verifier, S256 challenge). The verifier is 86 URL-safe characters."""
    verifier = secrets.token_urlsafe(64)
    return verifier, pkce_challenge(verifier)


def authorize_url(redirect_uri: str, state: str, challenge: str) -> str:
    query = urlencode({
        "client_id": settings.HACKATIME_OAUTH_CLIENT_ID,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": SCOPE,
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    })
    return f"{_url('/oauth/authorize')}?{query}"


def _post(path: str, data: dict) -> requests.Response:
    try:
        return requests.post(_url(path), data=data, timeout=TIMEOUT)
    except requests.RequestException as exc:
        raise HackatimeError(f"POST {path} failed: {exc.__class__.__name__}") from exc


def exchange_code(code: str, redirect_uri: str, verifier: str) -> str:
    """Trade the authorization code for an access token."""
    response = _post("/oauth/token", {
        "grant_type": "authorization_code",
        "client_id": settings.HACKATIME_OAUTH_CLIENT_ID,
        "client_secret": settings.HACKATIME_OAUTH_CLIENT_SECRET,
        "code": code,
        "redirect_uri": redirect_uri,
        "code_verifier": verifier,
    })
    if response.status_code != 200:
        raise HackatimeError(f"token exchange returned HTTP {response.status_code}")
    try:
        token = response.json()["access_token"]
    except (ValueError, KeyError, TypeError) as exc:
        raise HackatimeError("token exchange returned no access_token") from exc
    if not isinstance(token, str) or not token:
        raise HackatimeError("token exchange returned an empty access_token")
    return token


def revoke(token: str) -> None:
    """Best effort: a failed revoke must never block disconnecting or deleting."""
    if not is_configured():
        return
    try:
        _post("/oauth/revoke", {
            "token": token,
            "client_id": settings.HACKATIME_OAUTH_CLIENT_ID,
            "client_secret": settings.HACKATIME_OAUTH_CLIENT_SECRET,
        })
    except HackatimeError:
        log.warning("Hackatime token revoke failed; the token was still removed here")


# --- Heartbeats ---------------------------------------------------------------------

def _iso(ts: datetime) -> str:
    return ts.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def heartbeats(token: str, start: datetime, end: datetime) -> list[tuple[datetime, str]]:
    """The student's heartbeats in [start, end), as (UTC time, project name).

    Heartbeats with no usable time are skipped rather than failing the whole day
    (formats change; one odd row shouldn't drop a student's editor time).
    """
    try:
        response = requests.get(
            _url("/api/v1/my/heartbeats"),
            params={"start_time": _iso(start), "end_time": _iso(end)},
            headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
            timeout=TIMEOUT,
        )
    except requests.RequestException as exc:
        raise HackatimeError(f"heartbeats request failed: {exc.__class__.__name__}") from exc
    if response.status_code in (401, 403):
        raise HackatimeAuthError(f"heartbeats returned HTTP {response.status_code}")
    if response.status_code != 200:
        raise HackatimeError(f"heartbeats returned HTTP {response.status_code}")
    try:
        rows = response.json()["heartbeats"]
    except (ValueError, KeyError, TypeError) as exc:
        raise HackatimeError("heartbeats response had no 'heartbeats' list") from exc
    if not isinstance(rows, list):
        raise HackatimeError("heartbeats response had no 'heartbeats' list")

    out: list[tuple[datetime, str]] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        raw_time, project = row.get("time"), row.get("project")
        if isinstance(raw_time, bool) or not isinstance(raw_time, (int, float)):
            continue
        if not isinstance(project, str) or not project:
            continue
        try:
            ts = datetime.fromtimestamp(raw_time, tz=UTC)
        except (OverflowError, OSError, ValueError):   # nan, inf, absurd years
            continue
        if start <= ts < end:      # the server's window is the contract; double-check it
            out.append((ts, project))
    return out
