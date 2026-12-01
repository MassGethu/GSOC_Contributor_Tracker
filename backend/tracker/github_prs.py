"""A student's PRs on their registered repo, from GitHub's public search API (B5, Season view).

    GET https://api.github.com/search/issues?q=repo:<owner/name> author:<user> type:pr

Run hourly by `sync_github_prs`, never during a page view: unauthenticated search allows
about 10 requests a minute. With GITHUB_TOKEN set (the workflow passes Actions' own
token) the limit is 30 a minute, plenty for a club.
"""
from __future__ import annotations

import os
from datetime import datetime

import requests

API = "https://api.github.com/search/issues"
TIMEOUT = 20
KEEP = 100          # one page: a whole GSoC season for one student, with room to spare


class GitHubError(Exception):
    """GitHub was unreachable, rate-limited us, or answered with something unusable."""


def _state(item: dict) -> str:
    if (item.get("pull_request") or {}).get("merged_at"):
        return "merged"
    return "open" if item.get("state") == "open" else "closed"


def _when(value) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else None


def recent_prs(full_name: str, github_username: str) -> list[dict]:
    """Newest first, at most KEEP. Only public fields that GitHub shows anyone.
    Timestamps come back as aware datetimes; an item without a valid created_at is dropped."""
    headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    try:
        response = requests.get(API, headers=headers, timeout=TIMEOUT, params={
            "q": f"repo:{full_name} author:{github_username} type:pr",
            "sort": "created", "order": "desc", "per_page": KEEP})
    except requests.RequestException as exc:
        raise GitHubError(f"search failed: {exc.__class__.__name__}") from exc
    if response.status_code == 422:
        return []        # repo or user doesn't exist (renamed, typo): nothing to show
    if response.status_code != 200:
        raise GitHubError(f"search returned HTTP {response.status_code}")
    try:
        items = response.json()["items"]
    except (ValueError, KeyError, TypeError) as exc:
        raise GitHubError("search response had no items") from exc

    prs = []
    for item in items if isinstance(items, list) else []:
        url, number = item.get("html_url"), item.get("number")
        if not isinstance(url, str) or not url.startswith("https://github.com/"):
            continue
        if not isinstance(number, int) or number < 1:
            continue
        created = _when(item.get("created_at"))
        if created is None:
            continue
        prs.append({"number": number, "title": str(item.get("title") or "")[:200],
                    "url": url, "state": _state(item), "created_at": created,
                    "merged_at": _when((item.get("pull_request") or {}).get("merged_at"))})
    return prs
