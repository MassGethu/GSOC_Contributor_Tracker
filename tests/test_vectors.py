"""Run core/test_vectors.json against core/intervals.py.

The same JSON file is the test suite for the extension's JS port (E3), so if a
case passes here and fails there, the JS port is wrong — not the vectors.
"""
import json
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest

from core import intervals

VECTORS = json.loads((Path(intervals.__file__).parent / "test_vectors.json").read_text())


def ts(text: str) -> datetime:
    # Python 3.10's fromisoformat doesn't accept a trailing "Z".
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def pairs(items):
    return [(ts(start), ts(end)) for start, end in items]


def cases(group):
    return pytest.mark.parametrize("case", VECTORS[group], ids=lambda c: c["name"])


def check(case, run, expected):
    if case.get("error"):
        with pytest.raises(ValueError):
            run()
    else:
        assert run() == expected(case)


def test_constants_match_code():
    c = VECTORS["constants"]
    assert intervals.GAP == timedelta(seconds=c["gap_seconds"])
    assert intervals.TAIL == timedelta(seconds=c["tail_seconds"])
    assert intervals.MAX_INTERVAL == timedelta(seconds=c["max_interval_seconds"])
    assert str(intervals.IST) == c["day_timezone"]


@cases("sessionize")
def test_sessionize(case):
    check(case, lambda: intervals.sessionize([ts(e) for e in case["events"]]),
          lambda c: pairs(c["expected"]))


@cases("union")
def test_union(case):
    check(case, lambda: intervals.union(pairs(case["intervals"])),
          lambda c: pairs(c["expected"]))


@cases("total")
def test_total(case):
    check(case, lambda: intervals.total(pairs(case["intervals"])),
          lambda c: timedelta(seconds=c["expected_seconds"]))


@cases("split_long")
def test_split_long(case):
    check(case, lambda: intervals.split_long(pairs(case["intervals"])),
          lambda c: pairs(c["expected"]))


@cases("daily_totals")
def test_daily_totals(case):
    check(case, lambda: intervals.daily_totals(pairs(case["intervals"])),
          lambda c: {date.fromisoformat(d): timedelta(seconds=s)
                     for d, s in c["expected"].items()})
