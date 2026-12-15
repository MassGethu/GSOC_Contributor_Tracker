"""Numbers for the members dashboard (B5, API.md §7). No views here: views.py renders.

Everything is the last 7 IST days, today included, and every total goes through
core.intervals, so it's deduplicated the same way everywhere:

    total effort  = union of all human intervals, all sources
    editor        = hackatime
    AI chat       = chatgpt + claude_web + gemini
    coding agents = codex + claude_code (+ antigravity later)

Per-source numbers overlap (ChatGPT open while Claude Code runs), so they don't add
up to the total. That's correct, and the page says so.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta

from django.db.models import Max

from core.intervals import IST, union
from tracker.models import ActivityInterval, Student

GROUPS = {
    "editor": {"hackatime"},
    "chat": {"chatgpt", "claude_web", "gemini"},
    "agent": {"codex", "claude_code", "antigravity"},
}
GROUP_LABELS = {"editor": "Editor", "chat": "AI chat", "agent": "Coding agents"}
GROUP_OF = {source: group for group, sources in GROUPS.items() for source in sources}
DAYS = 7
ACTIVE_DAY = timedelta(minutes=1)     # less than this in a day doesn't make it "active"
MIN_SCALE = timedelta(hours=2)        # bar scale never zooms in past this


@dataclass
class Segment:          # one block on a 24 h day strip, as % of the day
    group: str
    left: float
    width: float


@dataclass
class Day:
    date: date
    total: timedelta = timedelta()
    by_group: dict = field(default_factory=lambda: {g: timedelta() for g in GROUPS})
    segments: list = field(default_factory=list)
    future: bool = False      # a month view's days after today

    @property
    def active(self) -> bool:
        return self.total >= ACTIVE_DAY

    @property
    def stack(self) -> list[tuple[str, float]]:
        """Each source's share of this day's bar, in %. Sources overlap, so their raw
        times can sum past the deduplicated total; the bar shows their proportions."""
        raw = sum(self.by_group.values(), timedelta())
        if not raw:
            return []
        return [(g, round(t / raw * 100, 2)) for g, t in self.by_group.items() if t]


@dataclass
class Row:
    student: Student
    repos: list
    days: list
    total: timedelta = timedelta()
    by_group: dict = field(default_factory=lambda: {g: timedelta() for g in GROUPS})
    last_active: datetime | None = None

    @property
    def active_days(self) -> int:
        return sum(day.active for day in self.days)

    @property
    def source_breakdown(self) -> dict:
        """Share of grouped time, including overlap between groups."""
        total = sum(self.by_group.values(), timedelta())
        stops = None
        if total:
            editor = self.by_group["editor"]
            stops = (editor / total * 100, (editor + self.by_group["chat"]) / total * 100)
        sources = [
            (group, label, self.by_group[group], self.by_group[group] / total * 100 if total else 0)
            for group, label in GROUP_LABELS.items()
        ]
        return {"stops": stops, "sources": sources}

    @property
    def prs(self) -> list:
        """All their PRs across registered repos, newest first (prefetched, no queries)."""
        prs = [pr for repo in self.repos for pr in repo.pull_requests.all()]
        return sorted(prs, key=lambda pr: pr.created_at, reverse=True)

    @property
    def latest_pr(self):
        prs = self.prs
        return prs[0] if prs else None


def window(now: datetime) -> tuple[list[date], datetime, datetime]:
    """The last 7 IST dates (oldest first) and the window's [start, end)."""
    today = now.astimezone(IST).date()
    dates = [today - timedelta(days=DAYS - 1 - n) for n in range(DAYS)]
    start = datetime.combine(dates[0], time.min, tzinfo=IST)
    return dates, start, now


def _total(intervals) -> timedelta:
    return sum((end - start for start, end in union(intervals)), timedelta())


def _build(student: Student, intervals: list, dates: list[date], start: datetime,
           end: datetime) -> Row:
    """`intervals`: (source, start, end) for this student, any overlap with the window."""
    clipped = []
    for source, s, e in intervals:
        s, e = max(s, start), min(e, end)
        if e > s and source in GROUP_OF:
            clipped.append((GROUP_OF[source], s, e))

    row = Row(student=student, repos=list(student.repos.all()),
              days=[Day(date=d) for d in dates])
    row.total = _total((s, e) for _, s, e in clipped)
    for group in GROUPS:
        row.by_group[group] = _total((s, e) for g, s, e in clipped if g == group)

    for day in row.days:
        day_start = datetime.combine(day.date, time.min, tzinfo=IST)
        day_end = day_start + timedelta(days=1)
        in_day = [(g, max(s, day_start), min(e, day_end)) for g, s, e in clipped
                  if s < day_end and e > day_start]
        day.total = _total((s, e) for _, s, e in in_day)
        for group in GROUPS:
            blocks = union((s, e) for g, s, e in in_day if g == group)
            day.by_group[group] = sum((e - s for s, e in blocks), timedelta())
            day.segments += [Segment(group, (s - day_start) / timedelta(days=1) * 100,
                                     max((e - s) / timedelta(days=1) * 100, 0.35))
                             for s, e in blocks]
    return row


def _intervals_by_student(student_ids, start: datetime, end: datetime) -> dict:
    out: dict = {sid: [] for sid in student_ids}
    rows = (ActivityInterval.objects
            .filter(student_id__in=student_ids, kind="human", end__gt=start, start__lt=end)
            .values_list("student_id", "source", "start", "end"))
    for sid, source, s, e in rows:
        out[sid].append((source, s, e))
    return out


def members(now: datetime) -> tuple[list[Row], list[date], timedelta]:
    """Every consented student, alphabetical (never by hours), plus the shared bar scale."""
    dates, start, end = window(now)
    students = list(Student.objects.filter(consented_at__isnull=False)
                    .prefetch_related("repos__pull_requests").order_by("github_username"))
    ids = [s.id for s in students]
    by_student = _intervals_by_student(ids, start, end)
    last = dict(ActivityInterval.objects.filter(student_id__in=ids, kind="human")
                .values("student_id").annotate(last=Max("end"))
                .values_list("student_id", "last"))
    rows = []
    for student in students:
        row = _build(student, by_student[student.id], dates, start, end)
        row.last_active = last.get(student.id)
        rows.append(row)
    rows.sort(key=lambda r: r.student.github_username.lower())
    peak = max((day.total for row in rows for day in row.days), default=timedelta())
    return rows, dates, max(peak, MIN_SCALE)


def member(student: Student, now: datetime, period=None) -> tuple[Row, list[date]]:
    """One student's row for the last 7 days, or for `period` (web/periods.py, J2): any
    past week or month, built exactly like the dashboard's row for those days."""
    if period is None:
        dates, start, end = window(now)
    else:
        dates, (start, end) = period.dates, period.bounds(now)
    row = _build(student, _intervals_by_student([student.id], start, end)[student.id],
                 dates, start, end)
    today = now.astimezone(IST).date()
    for day in row.days:
        day.future = day.date > today
    row.last_active = (ActivityInterval.objects.filter(student=student, kind="human")
                       .aggregate(last=Max("end"))["last"])
    return row, dates


def union_total(rows: list[Row]) -> timedelta:
    """Everyone's effort added up. Each student's total is already deduplicated, and
    students don't overlap each other, so a plain sum is right."""
    return sum((row.total for row in rows), timedelta())


def chart_scale(peak: timedelta | None) -> tuple[timedelta, list[int]]:
    """A round top for a 7-day chart, and its gridlines as (hours, % of height)."""
    peak = max(peak or timedelta(), timedelta(hours=1))
    for top in (1, 2, 3, 4, 6, 8, 10, 12, 16, 20, 24):
        if peak <= timedelta(hours=top):
            break
    step = 1 if top <= 4 else 2 if top <= 8 else 4
    return timedelta(hours=top), [(h, round(h / top * 100, 2)) for h in range(step, top + 1, step)]
