"""Shared time logic for the GSoC tracker.

Every source (Hackatime heartbeats, agent user-messages, extension ticks) goes
through the same two steps:

    sessionize(events)  -> list of (start, end) blocks for one source
    union(intervals)    -> overlapping blocks merged, so nothing is counted twice

See docs/API.md §4. Do not write a second version of this logic elsewhere —
port this file (e.g. to JS for the extension) and keep the tests passing.
"""
from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

GAP = timedelta(minutes=5)
TAIL = timedelta(minutes=2)
MAX_INTERVAL = timedelta(minutes=60)
IST = ZoneInfo("Asia/Kolkata")

Interval = tuple[datetime, datetime]


def _require_aware(ts: datetime) -> None:
    if ts.tzinfo is None:
        raise ValueError("timestamps must be timezone-aware (use UTC)")


def sessionize(events: Iterable[datetime], gap: timedelta = GAP,
               tail: timedelta = TAIL) -> list[Interval]:
    """Group event timestamps into activity blocks.

    Events no more than `gap` apart form one block; each block runs from its
    first event to its last event + `tail`. A single isolated event therefore
    counts as `tail` of activity.
    """
    events = list(events)
    for t in events:  # check before sorting: a naive/aware mix would crash sorted()
        _require_aware(t)
    ts = sorted(events)
    if not ts:
        return []

    blocks: list[Interval] = []
    start = prev = ts[0]
    for t in ts[1:]:
        if t - prev <= gap:
            prev = t
            continue
        blocks.append((start, prev + tail))
        start = prev = t
    blocks.append((start, prev + tail))
    return union(blocks)  # tails can make adjacent blocks touch


def _check_interval(start: datetime, end: datetime) -> None:
    _require_aware(start)
    _require_aware(end)
    if end <= start:
        raise ValueError(f"interval end {end} is not after start {start}")


def union(intervals: Iterable[Interval]) -> list[Interval]:
    """Merge overlapping or touching intervals. Input order doesn't matter."""
    items = list(intervals)
    for start, end in items:  # validate before sorting, same reason as sessionize
        _check_interval(start, end)
    merged: list[Interval] = []
    for start, end in sorted(items):
        if merged and start <= merged[-1][1]:
            if end > merged[-1][1]:
                merged[-1] = (merged[-1][0], end)
        else:
            merged.append((start, end))
    return merged


def split_long(intervals: Iterable[Interval],
               max_len: timedelta = MAX_INTERVAL) -> list[Interval]:
    """Cut intervals into pieces no longer than `max_len` (the API's limit)."""
    out: list[Interval] = []
    for start, end in intervals:
        _check_interval(start, end)
        while end - start > max_len:
            out.append((start, start + max_len))
            start += max_len
        out.append((start, end))
    return out


def total(intervals: Iterable[Interval]) -> timedelta:
    """Total time after de-duplication."""
    return sum((e - s for s, e in union(intervals)), timedelta())


def daily_totals(intervals: Iterable[Interval], tz: ZoneInfo = IST) -> dict[date, timedelta]:
    """Deduplicated time per calendar day in `tz`, splitting at local midnight."""
    days: dict[date, timedelta] = defaultdict(timedelta)
    for start, end in union(intervals):
        cur = start.astimezone(tz)
        end_local = end.astimezone(tz)
        while cur < end_local:
            next_midnight = datetime.combine(cur.date() + timedelta(days=1),
                                             datetime.min.time(), tzinfo=tz)
            piece_end = min(end_local, next_midnight)
            days[cur.date()] += piece_end - cur
            cur = piece_end
    return dict(days)
