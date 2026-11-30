from datetime import date, datetime, timedelta, timezone

import pytest

from core.intervals import daily_totals, sessionize, split_long, total, union

UTC = timezone.utc


def t(h, m, s=0, day=2):
    return datetime(2026, 12, day, h, m, s, tzinfo=UTC)


def mins(n):
    return timedelta(minutes=n)


# --- sessionize -------------------------------------------------------------

def test_empty():
    assert sessionize([]) == []


def test_single_event_counts_as_tail():
    assert sessionize([t(10, 0)]) == [(t(10, 0), t(10, 2))]


def test_events_within_gap_form_one_block():
    events = [t(10, 0), t(10, 4), t(10, 9)]
    assert sessionize(events) == [(t(10, 0), t(10, 11))]


def test_gap_over_five_minutes_splits():
    events = [t(10, 0), t(10, 10)]
    assert sessionize(events) == [(t(10, 0), t(10, 2)), (t(10, 10), t(10, 12))]


def test_unsorted_input():
    assert sessionize([t(10, 4), t(10, 0)]) == [(t(10, 0), t(10, 6))]


def test_naive_timestamps_rejected():
    with pytest.raises(ValueError):
        sessionize([datetime(2026, 12, 2, 10, 0)])


def test_agent_runtime_not_counted():
    # Student sends one prompt; the agent works for 40 minutes; student replies.
    # Only user-message timestamps are passed in, so this is two short blocks.
    user_msgs = [t(10, 0), t(10, 40)]
    assert total(sessionize(user_msgs)) == mins(4)


def test_mixed_naive_and_aware_rejected_with_value_error():
    # Without the up-front check, sorted() raises TypeError instead.
    with pytest.raises(ValueError):
        sessionize([t(10, 0), datetime(2026, 12, 2, 10, 1)])


def test_growing_session_keeps_same_start():
    # Rescanning a session that kept going must give the same start and a later
    # end. The server relies on this to extend the stored interval (API.md §3).
    first = sessionize([t(10, 0), t(10, 4)])
    later = sessionize([t(10, 0), t(10, 4), t(10, 8)])
    assert first[0][0] == later[0][0]
    assert later[0][1] > first[0][1]


# --- union / dedup ----------------------------------------------------------

def test_overlap_across_sources_counted_once():
    hackatime = [(t(10, 0), t(10, 30))]
    claude_code = [(t(10, 10), t(10, 40))]
    chatgpt = [(t(11, 0), t(11, 10))]
    assert total(hackatime + claude_code + chatgpt) == mins(50)


def test_touching_intervals_merge():
    assert union([(t(10, 0), t(10, 5)), (t(10, 5), t(10, 9))]) == [(t(10, 0), t(10, 9))]


def test_contained_interval():
    assert union([(t(10, 0), t(11, 0)), (t(10, 10), t(10, 20))]) == [(t(10, 0), t(11, 0))]


def test_bad_interval_rejected():
    with pytest.raises(ValueError):
        union([(t(10, 5), t(10, 0))])


def test_naive_end_rejected():
    with pytest.raises(ValueError):
        union([(t(10, 0), datetime(2026, 12, 2, 10, 5))])


# --- split_long ---------------------------------------------------------------

def test_split_long_respects_api_limit():
    pieces = split_long([(t(9, 0), t(11, 30))])
    assert pieces == [(t(9, 0), t(10, 0)), (t(10, 0), t(11, 0)), (t(11, 0), t(11, 30))]
    assert all(e - s <= mins(60) for s, e in pieces)


def test_split_long_rejects_bad_interval():
    with pytest.raises(ValueError):
        split_long([(t(10, 5), t(10, 0))])


# --- daily_totals (IST) -------------------------------------------------------

def test_daily_split_at_ist_midnight():
    # 18:00–19:00 UTC on Dec 2 = 23:30 Dec 2 → 00:30 Dec 3 in IST
    result = daily_totals([(t(18, 0), t(19, 0))])
    assert result == {date(2026, 12, 2): mins(30), date(2026, 12, 3): mins(30)}


def test_daily_totals_dedupe_first():
    result = daily_totals([(t(4, 0), t(5, 0)), (t(4, 30), t(5, 30))])
    assert result == {date(2026, 12, 2): mins(90)}
