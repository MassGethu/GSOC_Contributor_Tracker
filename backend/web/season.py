"""Numbers for the season view: the whole GSoC season, not just the last 7 days.

Same rules as the 7-day dashboard (web/dashboard.py): human intervals only, every total
deduplicated through core.intervals.union, IST days. A season week is 7 days counted from
the season's first day (week 1 = starts_on … starts_on + 6), so weeks line up with the
season track and milestones, not with the calendar.

Shading uses fixed thresholds, never "relative to the busiest member": a darker cell
means more time, the same for everyone. Nobody is ranked.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta

from django.db.models import Max

from core.intervals import IST, daily_totals, union
from tracker.models import ActivityInterval, Season, Student

from .dashboard import GROUP_OF, GROUPS

H, MIN = timedelta(hours=1), timedelta(minutes=1)
DAY_LEVELS = [MIN, 30 * MIN, 90 * MIN, 3 * H]        # level 1..4 starts at each threshold
WEEK_LEVELS = [MIN, 3 * H, 8 * H, 15 * H]
ACTIVE_WEEK = 30 * MIN                                # same bar as the public summary


def level(total: timedelta, thresholds) -> int:
    return sum(total >= t for t in thresholds)


def _zero() -> dict:
    return {g: timedelta() for g in GROUPS}


@dataclass
class Cell:                      # one day or one week of one member
    start: date
    end: date                    # inclusive
    future: bool = False
    total: timedelta = timedelta()
    by_group: dict = field(default_factory=_zero)
    level: int = 0
    week: int = 0                # 0-based season week (days: the week they're in)
    opened: int = 0              # weeks only: PRs opened / merged that week
    merged: int = 0

    @property
    def days(self) -> int:
        return (self.end - self.start).days + 1

    @property
    def stack(self) -> list[tuple[str, float]]:
        raw = sum(self.by_group.values(), timedelta())
        return [(g, round(t / raw * 100, 2)) for g, t in self.by_group.items() if t] if raw else []


@dataclass
class Mark:                      # a milestone on the season track
    name: str
    on: date
    pct: float                   # position along the track, % of the season
    week: int                    # 0-based season week it falls in
    passed: bool


@dataclass
class Frame:
    """The season's shape, shared by every member's row."""
    season: Season
    today: date
    days: list[date]
    weeks: list[tuple[date, date]]
    marks: list[Mark]

    @property
    def total_days(self) -> int:
        return len(self.days)

    @property
    def elapsed_days(self) -> int:
        return max(0, min((self.today - self.season.starts_on).days + 1, self.total_days))

    @property
    def progress(self) -> float:
        return round(self.elapsed_days / self.total_days * 100, 2)

    @property
    def week_spans(self) -> list[tuple[int, int, bool]]:
        """(1-based week number, days in it, is a label shown) for axes that must line up
        with the week cells. Labels thin out on long seasons so they never collide."""
        every = 1 if len(self.weeks) <= 10 else 2 if len(self.weeks) <= 20 else 4
        return [(n + 1, (last - first).days + 1, n % every == 0)
                for n, (first, last) in enumerate(self.weeks)]

    @property
    def days_left(self) -> int:
        return max(0, (self.season.ends_on - self.today).days)

    @property
    def days_to_start(self) -> int:
        return max(0, (self.season.starts_on - self.today).days)

    @property
    def current_week(self) -> int | None:
        """1-based, or None before/after the season."""
        if not self.season.starts_on <= self.today <= self.season.ends_on:
            return None
        return (self.today - self.season.starts_on).days // 7 + 1

    @property
    def elapsed_weeks(self) -> int:
        return -(-self.elapsed_days // 7)      # weeks started so far

    @property
    def status(self) -> str:
        if self.today < self.season.starts_on:
            return "upcoming"
        return "live" if self.today <= self.season.ends_on else "ended"


@dataclass
class SeasonRow:
    student: Student
    repos: list
    days: list[Cell]
    weeks: list[Cell]
    total: timedelta = timedelta()
    by_group: dict = field(default_factory=_zero)
    last_active: datetime | None = None
    prs: list = field(default_factory=list)          # PullRequests created or merged in season

    @property
    def active_weeks(self) -> int:
        return sum(w.total >= ACTIVE_WEEK for w in self.weeks)

    @property
    def merged(self) -> int:
        return sum(1 for pr in self.prs if pr.merged_at)

    @property
    def last7(self) -> timedelta:
        past = [d for d in self.days if not d.future]
        return sum((d.total for d in past[-7:]), timedelta())

    @property
    def prev7(self) -> timedelta:
        past = [d for d in self.days if not d.future]
        return sum((d.total for d in past[-14:-7]), timedelta())

    @property
    def peak_week(self) -> timedelta:
        return max((w.total for w in self.weeks), default=timedelta())


def frame(season: Season, now: datetime) -> Frame:
    today = now.astimezone(IST).date()
    first, last = season.starts_on, season.ends_on
    days = [first + timedelta(days=n) for n in range((last - first).days + 1)]
    weeks = [(days[i], days[min(i + 6, len(days) - 1)]) for i in range(0, len(days), 7)]
    marks = [Mark(m.name, m.on, round(((m.on - first).days + 0.5) / len(days) * 100, 2),
                  (m.on - first).days // 7, m.on <= today)
             for m in season.milestones.all() if first <= m.on <= last]
    return Frame(season, today, days, weeks, marks)


def _bounds(fr: Frame, now: datetime) -> tuple[datetime, datetime]:
    start = datetime.combine(fr.season.starts_on, time.min, tzinfo=IST)
    end = datetime.combine(fr.season.ends_on + timedelta(days=1), time.min, tzinfo=IST)
    return start, min(end, now)


def _per_day(blocks, first: date, n: int) -> list[timedelta]:
    """Spread non-overlapping [s, e) blocks over IST days."""
    out = [timedelta()] * n
    for s, e in blocks:
        day = s.astimezone(IST).date()
        while True:
            index = (day - first).days
            day_start = datetime.combine(day, time.min, tzinfo=IST)
            day_end = day_start + timedelta(days=1)
            if 0 <= index < n:
                out[index] += min(e, day_end) - max(s, day_start)
            if e <= day_end:
                break
            day += timedelta(days=1)
    return out


def _row(student, intervals, fr: Frame, start: datetime, end: datetime) -> SeasonRow:
    clipped = [(GROUP_OF[src], max(s, start), min(e, end)) for src, s, e in intervals
               if src in GROUP_OF and min(e, end) > max(s, start)]
    n = fr.total_days
    days = [Cell(d, d, future=d > fr.today, week=i // 7) for i, d in enumerate(fr.days)]

    overall = union((s, e) for _, s, e in clipped)
    for cell, t in zip(days, _per_day(overall, fr.days[0], n)):
        cell.total, cell.level = t, level(t, DAY_LEVELS)
    row = SeasonRow(student=student, repos=list(student.repos.all()), days=days, weeks=[])
    row.total = sum((e - s for s, e in overall), timedelta())
    for group in GROUPS:
        blocks = union((s, e) for g, s, e in clipped if g == group)
        row.by_group[group] = sum((e - s for s, e in blocks), timedelta())
        for cell, t in zip(days, _per_day(blocks, fr.days[0], n)):
            cell.by_group[group] = t

    for i, (first, last) in enumerate(fr.weeks):
        chunk = days[i * 7:i * 7 + 7]
        week = Cell(first, last, future=first > fr.today, week=i)
        week.total = sum((d.total for d in chunk), timedelta())       # days never overlap
        for group in GROUPS:
            week.by_group[group] = sum((d.by_group[group] for d in chunk), timedelta())
        week.level = level(week.total, WEEK_LEVELS)
        row.weeks.append(week)

    row.prs = sorted((pr for repo in row.repos for pr in repo.pull_requests.all()
                      if start <= pr.created_at < end
                      or (pr.merged_at and start <= pr.merged_at < end)),
                     key=lambda pr: pr.created_at, reverse=True)

    def week_of(moment):
        index = (moment.astimezone(IST).date() - fr.days[0]).days // 7
        return row.weeks[index] if 0 <= index < len(row.weeks) else None
    for pr in row.prs:
        if start <= pr.created_at < end and (week := week_of(pr.created_at)):
            week.opened += 1
        if pr.merged_at and start <= pr.merged_at < end and (week := week_of(pr.merged_at)):
            week.merged += 1
    return row


def _intervals(student_ids, start, end) -> dict:
    out: dict = {sid: [] for sid in student_ids}
    for sid, source, s, e in (ActivityInterval.objects
                              .filter(student_id__in=student_ids, kind="human",
                                      end__gt=start, start__lt=end)
                              .values_list("student_id", "source", "start", "end")):
        out[sid].append((source, s, e))
    return out


def contribution_calendar(student: Student, now: datetime) -> dict:
    """Tracked effort over 365 IST days, laid out in Monday-first weeks."""
    today = now.astimezone(IST).date()
    first = today - timedelta(days=364)
    start = datetime.combine(first, time.min, tzinfo=IST)
    intervals = _intervals([student.pk], start, now)[student.pk]
    totals = daily_totals(
        (max(s, start), min(e, now)) for source, s, e in intervals if source in GROUP_OF
    )
    months, days = [], []
    for offset in range(365):
        day = first + timedelta(days=offset)
        week, weekday = divmod(first.weekday() + offset, 7)
        column = week + 1
        if not offset or day.day == 1:
            # If the first partial month is too short for a label, favor the next month.
            if months and column - months[-1][1] < 3:
                months.pop()
            months.append((day, column))
        total = totals.get(day, timedelta())
        days.append((day, total, level(total, DAY_LEVELS), weekday + 1, column))
    return {"days": days, "months": months, "weeks": column}


def _last_active(student_ids) -> dict:
    return dict(ActivityInterval.objects.filter(student_id__in=student_ids, kind="human")
                .values("student_id").annotate(last=Max("end"))
                .values_list("student_id", "last"))


def current(now: datetime) -> Season | None:
    return Season.current(now.astimezone(IST).date())


def every() -> list[Season]:
    """Every season, newest first: the season picker's links."""
    return list(Season.objects.all())

def chosen(value, now: datetime) -> Season | None:
    """The season a `?season=<id>` link asks for (J3), else the current one."""
    if value and str(value).isdigit():
        if (season := Season.objects.filter(pk=int(value)).prefetch_related("milestones").first()):
            return season
    return current(now)


def members(season: Season, now: datetime,
            ids: set[int] | None = None) -> tuple[Frame, list[SeasonRow]]:
    """Every consented member, alphabetical, over the whole season. `ids` narrows it to one
    mentor's students (web/roles.scope, B3); None is everyone."""
    fr = frame(season, now)
    start, end = _bounds(fr, now)
    consented = Student.objects.filter(consented_at__isnull=False)
    if ids is not None:
        consented = consented.filter(id__in=ids)
    students = list(consented.prefetch_related("repos__pull_requests").order_by("github_username"))
    ids = [s.id for s in students]
    by_student = _intervals(ids, start, end) if end > start else {i: [] for i in ids}
    last = _last_active(ids)
    rows = []
    for student in students:
        row = _row(student, by_student[student.id], fr, start, end)
        row.last_active = last.get(student.id)
        rows.append(row)
    rows.sort(key=lambda r: r.student.github_username.lower())
    return fr, rows


def member(season: Season, student: Student, now: datetime) -> tuple[Frame, SeasonRow]:
    fr = frame(season, now)
    start, end = _bounds(fr, now)
    intervals = _intervals([student.id], start, end)[student.id] if end > start else []
    row = _row(student, intervals, fr, start, end)
    row.last_active = _last_active([student.id]).get(student.id)
    return fr, row


def week_scale(peak: timedelta) -> tuple[timedelta, list[tuple[int, float]]]:
    """A round top for the weekly bars (never below 5 h) and gridlines as (hours, % of height)."""
    for top, step in ((5, 1), (10, 2), (15, 5), (20, 5), (30, 10), (40, 10), (60, 20),
                      (80, 20), (100, 25), (168, 42)):
        if peak <= top * H:
            break
    return top * H, [(h, round(h / top * 100, 2)) for h in range(step, top + 1, step)]
