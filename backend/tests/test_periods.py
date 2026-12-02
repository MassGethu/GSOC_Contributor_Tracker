"""J2 (#42): browse any past week or month on the member page."""
from datetime import UTC, date, datetime, timedelta

import pytest
from django.contrib.auth import get_user_model

from tracker.models import ActivityInterval, Student, TrackedRepo
from web import dashboard, periods

NOW = datetime(2026, 12, 2, 12, tzinfo=UTC)          # 17:30 IST, Wed 2 Dec 2026
TODAY = date(2026, 12, 2)


def p(**params):
    return periods.parse(params, NOW)


def test_default_is_the_last_7_days():
    got = p()
    assert (got.kind, got.first, got.last) == ("last7", date(2026, 11, 26), TODAY)
    assert got.heading == "Last 7 days" and got.elapsed == 7
    assert got.next_query is None and got.prev_query == "?week=2026-11-19"


def test_a_past_week_and_its_neighbours():
    got = p(week="2026-11-16")
    assert (got.kind, got.first, got.last) == ("week", date(2026, 11, 16), date(2026, 11, 22))
    assert got.heading == "16–22 Nov 2026" and got.phrase == "the week of 16 Nov 2026"
    assert got.prev_query == "?week=2026-11-09" and got.next_query == "?week=2026-11-23"
    assert p(week="2026-11-23").next_query == ""          # the next 7 days reach today: default
    assert p(week="2026-10-29").heading == "29 Oct – 4 Nov 2026"


def test_a_month_past_and_current():
    nov = p(month="2026-11")
    assert (nov.first, nov.last, nov.elapsed) == (date(2026, 11, 1), date(2026, 11, 30), 30)
    assert nov.heading == "November 2026" and len(nov.dates) == 30
    assert nov.prev_query == "?month=2026-10" and nov.next_query == "?month=2026-12"
    dec = p(month="2026-12")
    assert dec.next_query is None and dec.elapsed == 2 and len(dec.dates) == 31
    assert dec.week_query == ""                           # "7 days" from this month: the default
    assert nov.week_query == "?week=2026-11-01"
    assert p(week="2026-11-16").month_query == "?month=2026-11"


@pytest.mark.parametrize("params", [{"week": "nonsense"}, {"week": "2026-11-30"}, {"week": "2027-01-01"},
                                    {"week": "1999-01-01"}, {"month": "2026-13"}, {"month": "x"}])
def test_bad_or_current_values_fall_back_to_the_default(params):
    assert p(**params).kind == "last7"


def test_a_future_month_shows_this_one():
    got = p(month="2027-03")
    assert (got.kind, got.first) == ("month", date(2026, 12, 1))


def test_bounds_are_ist_midnights_and_stop_at_now():
    start, end = p(month="2026-12").bounds(NOW)
    assert start == datetime(2026, 11, 30, 18, 30, tzinfo=UTC) and end == NOW


# --- the page -----------------------------------------------------------------------------


def interval(student, repo, start, minutes):
    ActivityInterval.objects.create(student=student, repo=repo, source="hackatime", kind="human",
                                    start=start, end=start + timedelta(minutes=minutes),
                                    ref=f"h{start:%m%d%H%M}".ljust(64, "x"))


@pytest.fixture
def asha(db):
    user = get_user_model().objects.create_user(username="asha")
    student = Student.objects.create(user=user, github_username="asha", consented_at=datetime(2026, 5, 1, tzinfo=UTC))
    repo = TrackedRepo.objects.create(student=student, full_name="org/kolibri", hackatime_project="k")
    interval(student, repo, datetime(2026, 11, 10, 6, tzinfo=UTC), 90)      # in Nov, week of 9 Nov
    interval(student, repo, datetime(2026, 11, 10, 7, tzinfo=UTC), 60)      # overlaps: counted once
    interval(student, repo, datetime(2026, 12, 1, 6, tzinfo=UTC), 45)       # in the last 7 days
    return student


def test_a_past_week_totals_like_the_dashboard(asha):
    week, _ = dashboard.member(asha, NOW, p(week="2026-11-09"))
    month, _ = dashboard.member(asha, NOW, p(month="2026-11"))
    recent, dates = dashboard.member(asha, NOW)
    assert week.total == month.total == timedelta(minutes=120)
    assert recent.total == timedelta(minutes=45) and len(dates) == 7
    assert [d.date for d in week.days if d.total] == [date(2026, 11, 10)]


def test_the_current_month_marks_days_ahead(asha):
    row, dates = dashboard.member(asha, NOW, p(month="2026-12"))
    assert len(dates) == 31 and sum(d.future for d in row.days) == 29


def test_member_page_follows_the_url(client, monkeypatch, asha):
    monkeypatch.setattr("web.views.timezone.now", lambda: NOW)
    client.force_login(asha.user)
    html = client.get("/dashboard/students/asha/?month=2026-11").content.decode()
    assert "November 2026" in html and "of effort in November 2026" in html
    assert 'href="/dashboard/students/asha/?month=2026-10#days"' in html
    assert 'href="/dashboard/students/asha/?month=2026-12#days"' in html
    html = client.get("/dashboard/students/asha/?month=2026-12").content.decode()
    assert html.count('class="bar-col future"') == 29 and 'rel="next"' not in html
    html = client.get("/dashboard/students/asha/").content.decode()
    assert "Last 7 days" in html and "Back to now" not in html
