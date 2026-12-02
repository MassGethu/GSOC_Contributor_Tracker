"""All time (J3, #43): a member's whole history, not one season.

Same rules as every other view: human intervals only, totals deduplicated through
core.intervals.union (never the sum per source), IST days. An *active week* is a calendar
week, Monday to Sunday in IST, with 30 minutes or more: the same bar as the season view.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from core.intervals import IST, union
from tracker.models import ActivityInterval, Student

from .dashboard import GROUP_OF, GROUPS
from .season import ACTIVE_WEEK, _per_day


def _zero() -> dict:
    return {g: timedelta() for g in GROUPS}


@dataclass
class Lifetime:
    student: Student
    repos: list
    total: timedelta = timedelta()
    by_group: dict = field(default_factory=_zero)
    active_weeks: int = 0
    weeks: int = 0                   # calendar weeks from the first active one to this one
    opened: int = 0
    merged: int = 0
    first_active: date | None = None
    last_active: datetime | None = None


def _monday(day: date) -> date:
    return day - timedelta(days=day.weekday())


def _build(student: Student, intervals, now: datetime) -> Lifetime:
    clipped = [(GROUP_OF[src], s, min(e, now)) for src, s, e in intervals
               if src in GROUP_OF and min(e, now) > s]
    life = Lifetime(student=student, repos=list(student.repos.all()))
    prs = [pr for repo in life.repos for pr in repo.pull_requests.all()]
    life.opened = len(prs)
    life.merged = sum(1 for pr in prs if pr.merged_at)
    if not clipped:
        return life

    overall = union((s, e) for _, s, e in clipped)
    life.total = sum((e - s for s, e in overall), timedelta())
    for group in GROUPS:
        life.by_group[group] = sum((e - s for s, e in union((s, e) for g, s, e in clipped
                                                            if g == group)), timedelta())
    life.last_active = max(e for _, e in overall)

    first = overall[0][0].astimezone(IST).date()
    today = now.astimezone(IST).date()
    per_week: dict[date, timedelta] = {}
    for n, t in enumerate(_per_day(overall, first, (today - first).days + 1)):
        week = _monday(first + timedelta(days=n))
        per_week[week] = per_week.get(week, timedelta()) + t
    life.first_active = first
    life.active_weeks = sum(t >= ACTIVE_WEEK for t in per_week.values())
    life.weeks = (_monday(today) - _monday(first)).days // 7 + 1
    return life


def _intervals(student_ids, now) -> dict:
    out: dict = {sid: [] for sid in student_ids}
    for sid, source, s, e in (ActivityInterval.objects
                              .filter(student_id__in=student_ids, kind="human", start__lt=now)
                              .order_by("start")
                              .values_list("student_id", "source", "start", "end")):
        out[sid].append((source, s, e))
    return out


def members(now: datetime) -> list[Lifetime]:
    """Every consented member, alphabetical."""
    students = list(Student.objects.filter(consented_at__isnull=False)
                    .prefetch_related("repos__pull_requests").order_by("github_username"))
    by_student = _intervals([s.id for s in students], now)
    rows = [_build(s, by_student[s.id], now) for s in students]
    rows.sort(key=lambda r: r.student.github_username.lower())
    return rows


def member(student: Student, now: datetime) -> Lifetime:
    return _build(student, _intervals([student.id], now)[student.id], now)
