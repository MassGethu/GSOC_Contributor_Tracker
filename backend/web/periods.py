"""Which stretch of days the member page shows (J2, #42), read from its URL.

    (nothing)            the last 7 days, today included (the default, as before)
    ?week=2026-11-23     the 7 days starting that date
    ?month=2026-11       that calendar month

Every view is a plain GET URL, so it can be shared. Dates are IST days. A week or month
in the future, or a value that doesn't parse, falls back to the default rather than
erroring: a mistyped link still shows something useful.
"""
from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from core.intervals import IST

DAYS = 7
EARLIEST = date(2020, 1, 1)          # nothing older exists; stops silly URLs


@dataclass
class Period:
    kind: str                        # "last7" | "week" | "month"
    first: date
    last: date                       # inclusive
    today: date

    @property
    def dates(self) -> list[date]:
        return [self.first + timedelta(days=n) for n in range((self.last - self.first).days + 1)]

    @property
    def elapsed(self) -> int:
        """Days of the period up to today: the "of N" in "active days"."""
        return len([d for d in self.dates if d <= self.today])

    def bounds(self, now: datetime) -> tuple[datetime, datetime]:
        start = datetime.combine(self.first, time.min, tzinfo=IST)
        end = datetime.combine(self.last + timedelta(days=1), time.min, tzinfo=IST)
        return start, min(end, now)

    # --- words for the page ---------------------------------------------------------
    @property
    def heading(self) -> str:
        if self.kind == "last7":
            return "Last 7 days"
        if self.kind == "month":
            return f"{self.first:%B %Y}"
        same_month = self.first.month == self.last.month
        return (f"{self.first.day}–{self.last:%-d %b %Y}" if same_month
                else f"{self.first:%-d %b} – {self.last:%-d %b %Y}")

    @property
    def phrase(self) -> str:
        """Finishes "of effort in …"."""
        return {"last7": "the last 7 days", "week": f"the week of {self.first:%-d %b %Y}",
                "month": f"{self.first:%B %Y}"}[self.kind]

    # --- links (query strings; "" = the default view) --------------------------------
    @property
    def prev_query(self) -> str:
        if self.kind == "month":
            return f"?month={_month_before(self.first):%Y-%m}"
        return f"?week={self.first - timedelta(days=DAYS):%Y-%m-%d}"

    @property
    def next_query(self) -> str | None:
        if self.kind == "last7":
            return None
        if self.kind == "month":
            after = self.last + timedelta(days=1)
            return None if after > self.today else f"?month={after:%Y-%m}"
        after = self.first + timedelta(days=DAYS)
        if after + timedelta(days=DAYS - 1) >= self.today:
            return ""                          # the next week reaches today: the default view
        return f"?week={after:%Y-%m-%d}"

    @property
    def week_query(self) -> str:
        """The "7 days" toggle from a month: its first week, or the default if current."""
        if self.kind != "month":
            return "" if self.kind == "last7" else f"?week={self.first:%Y-%m-%d}"
        return "" if self.first <= self.today <= self.last else f"?week={self.first:%Y-%m-%d}"

    @property
    def month_query(self) -> str:
        """The "Month" toggle from a week: the month its last day falls in."""
        return f"?month={min(self.last, self.today):%Y-%m}"


def _month_before(first: date) -> date:
    return (first - timedelta(days=1)).replace(day=1)


def last7(today: date) -> Period:
    return Period("last7", today - timedelta(days=DAYS - 1), today, today)


def parse(params, now: datetime) -> Period:
    today = now.astimezone(IST).date()
    if week := params.get("week"):
        try:
            first = date.fromisoformat(week)
        except ValueError:
            return last7(today)
        if first + timedelta(days=DAYS - 1) >= today or first < EARLIEST:
            return last7(today)               # reaches today (or nonsense): same as the default
        return Period("week", first, first + timedelta(days=DAYS - 1), today)
    if month := params.get("month"):
        try:
            first = date.fromisoformat(f"{month}-01")
        except ValueError:
            return last7(today)
        if first > today or first < EARLIEST:
            first = today.replace(day=1)
        last = first.replace(day=calendar.monthrange(first.year, first.month)[1])
        return Period("month", first, last, today)
    return last7(today)
