"""The public summary for the club website (B6, API.md §3). Aggregates only.

Numbers come from web.dashboard, so the public total and the members dashboard can't
disagree: same 7 IST days, same deduplication, human intervals only.

Privacy:
  - no usernames, repo names or per-student numbers, ever
  - an organisation appears only with ORG_MIN members or more, so nobody is identifiable
    from "1 student at <org>"
"""
from __future__ import annotations

from collections import defaultdict
from datetime import UTC, datetime, timedelta

from web import dashboard

ACTIVE = timedelta(minutes=30)       # API.md §3: active = >= 30 min deduplicated effort
ORG_MIN = 2


def _when(value) -> datetime | None:
    """A GitHub ISO timestamp ("2026-12-01T10:00:00Z"), or None if missing or malformed."""
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else None


def build(now: datetime) -> dict:
    rows, _, _ = dashboard.members(now)
    _, start, end = dashboard.window(now)

    opened, merged = set(), set()
    org_members = defaultdict(set)
    for row in rows:
        for repo in row.repos:
            org_members[repo.full_name.split("/")[0].lower()].add(row.student.pk)
            for pr in repo.recent_prs:
                url = pr.get("url")
                created, merged_at = _when(pr.get("created_at")), _when(pr.get("merged_at"))
                if created and start <= created <= end:
                    opened.add(url)
                if merged_at and start <= merged_at <= end:
                    merged.add(url)

    total = dashboard.union_total(rows)
    return {
        "window_days": dashboard.DAYS,
        "members": len(rows),
        "active_members": sum(row.total >= ACTIVE for row in rows),
        "total_effort_hours": round(total / timedelta(hours=1), 1),
        "prs_opened": len(opened),
        "prs_merged": len(merged),
        "orgs": [{"name": name, "members": len(ids)}
                 for name, ids in sorted(org_members.items()) if len(ids) >= ORG_MIN],
        "updated_at": now.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
