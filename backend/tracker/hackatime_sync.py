"""Turn a student's Hackatime heartbeats into `hackatime` intervals (B4, API.md §4).

For each IST day the sync touches, it pulls the day **in full**, sessionizes the
heartbeats of each registered project with the shared rule (core.intervals), and
**replaces** that day's hackatime rows for that repo in one transaction. Re-pulling
whole days is what keeps a session cut in half by an hourly run stored as one
block instead of two overlapping ones.
"""
from __future__ import annotations

import hashlib
import logging
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from django.db import transaction
from django.utils import timezone

from core.intervals import IST, sessionize
from tracker import hackatime
from tracker.models import ActivityInterval, Student

log = logging.getLogger(__name__)

FIRST_SYNC_DAYS = 7      # a new connection backfills the dashboard's 7-day window
MAX_DAYS = 14            # never reach further back than ingest accepts (API.md §3)


@dataclass
class Result:
    days: int = 0
    intervals: int = 0
    disconnected: bool = False


def ist_day_bounds(day: date) -> tuple[datetime, datetime]:
    start = datetime.combine(day, time.min, tzinfo=IST)
    return start, start + timedelta(days=1)


def days_to_sync(last_synced: datetime | None, now: datetime) -> list[date]:
    """Every IST day from the one before the last sync up to today, oldest first.

    The day before is included because editors queue heartbeats while offline
    and upload them later, so yesterday can still change after midnight.
    """
    today = now.astimezone(IST).date()
    if last_synced is None:
        first = today - timedelta(days=FIRST_SYNC_DAYS - 1)
    else:
        first = last_synced.astimezone(IST).date() - timedelta(days=1)
    first = max(first, today - timedelta(days=MAX_DAYS - 1))
    return [first + timedelta(days=n) for n in range((today - first).days + 1)]


def day_ref(project: str, day: date) -> str:
    return hashlib.sha256(f"hackatime:{project}:{day.isoformat()}".encode()).hexdigest()


def day_intervals(events: list[datetime], day: date) -> list[tuple[datetime, datetime]]:
    """Sessionize one day's heartbeats, clipped to that IST day so neighbouring
    days never overlap (a block ending at 23:59 would otherwise spill past midnight)."""
    _, day_end = ist_day_bounds(day)
    out = []
    for start, end in sessionize(events):
        end = min(end, day_end)
        if end > start:
            out.append((start, end))
    return out


def sync_day(student: Student, day: date) -> int:
    """Re-pull one IST day and replace its hackatime rows. Returns rows written."""
    day_start, day_end = ist_day_bounds(day)
    beats = hackatime.heartbeats(student.hackatime_access_token, day_start, day_end)

    by_project: dict[str, list[datetime]] = {}
    for ts, project in beats:
        by_project.setdefault(project.casefold(), []).append(ts)

    written = 0
    with transaction.atomic():
        # Lock the student so the hourly job and a just-connected student's first pull
        # can't both delete-then-insert the same day and trip the unique constraint.
        Student.objects.select_for_update().filter(pk=student.pk).first()
        for repo in student.repos.all():
            project = repo.hackatime_project
            blocks = day_intervals(by_project.get(project.casefold(), []), day)
            ActivityInterval.objects.filter(
                student=student, repo=repo, source="hackatime",
                start__gte=day_start, start__lt=day_end).delete()
            ref = day_ref(project, day)
            ActivityInterval.objects.bulk_create([
                ActivityInterval(student=student, repo=repo, source="hackatime", kind="human",
                                 start=start, end=end, ref=ref)
                for start, end in blocks
            ])
            written += len(blocks)
    return written


def sync_student(student: Student, now: datetime | None = None) -> Result:
    """Sync every day since the last run. A rejected token disconnects the student
    (they see "Connect Hackatime" again); any other error propagates to the caller
    and `hackatime_last_synced` is left alone, so the next run retries those days."""
    now = now or timezone.now()
    result = Result()
    if not student.hackatime_connected or not student.repos.exists():
        return result
    try:
        for day in days_to_sync(student.hackatime_last_synced, now):
            result.intervals += sync_day(student, day)
            result.days += 1
    except hackatime.HackatimeAuthError:
        student.hackatime_access_token = None
        student.save(update_fields=["hackatime_access_token"])
        result.disconnected = True
        return result
    student.hackatime_last_synced = now
    student.save(update_fields=["hackatime_last_synced"])
    return result
