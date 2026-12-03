"""Season view: whole-season numbers, the season track, and the pages."""
from datetime import date, datetime, timedelta
from html import unescape

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError

from core.intervals import IST
from tracker.models import ActivityInterval, Milestone, PullRequest, Season, Student, TrackedRepo
from web import season as S

pytestmark = pytest.mark.django_db
M, H = timedelta(minutes=1), timedelta(hours=1)
START, END = date(2026, 11, 2), date(2026, 12, 27)        # 8 weeks, Mon 2 Nov – Sun 27 Dec
NOW = datetime(2026, 12, 2, 18, 0, tzinfo=IST)           # week 5, day 31


def at(d: date, hh=10, mm=0):
    return datetime(d.year, d.month, d.day, hh, mm, tzinfo=IST)


@pytest.fixture
def gsoc():
    season = Season.objects.create(name="GSoC 2026", starts_on=START, ends_on=END)
    Milestone.objects.create(season=season, name="Midterm", on=date(2026, 11, 30))
    Milestone.objects.create(season=season, name="Final", on=date(2026, 12, 21))
    return season


def make_student(name, consented=True, repo=None):
    user = get_user_model().objects.create_user(username=name)
    student = Student.objects.create(user=user, github_username=name,
                                     consented_at=NOW if consented else None)
    TrackedRepo.objects.create(student=student, full_name=repo or f"org/{name}",
                               hackatime_project="p")
    return student


def add(student, source, start, minutes, kind="human", ref="r"):
    ActivityInterval.objects.create(student=student, repo=student.repos.first(), source=source,
                                    kind=kind, start=start, end=start + minutes * M,
                                    ref=(ref * 64)[:64])


# --- Which season --------------------------------------------------------------------------

def test_current_season_contains_today_else_latest_started():
    old = Season.objects.create(name="2025", starts_on=date(2025, 5, 1), ends_on=date(2025, 8, 31))
    assert Season.current(date(2026, 1, 1)) == old               # between seasons: last one
    now = Season.objects.create(name="2026", starts_on=date(2026, 5, 1), ends_on=date(2026, 8, 31))
    Season.objects.create(name="2027", starts_on=date(2027, 5, 1), ends_on=date(2027, 8, 31))
    assert Season.current(date(2026, 6, 1)) == now
    assert Season.current(date(2025, 1, 1)) is None              # before any season


def test_milestone_must_be_inside_its_season(gsoc):
    with pytest.raises(ValidationError):
        Milestone(season=gsoc, name="Too late", on=date(2027, 1, 5)).full_clean()


# --- The frame (season track) --------------------------------------------------------------

def test_frame_weeks_progress_and_milestones(gsoc):
    fr = S.frame(gsoc, NOW)
    assert fr.total_days == 56 and len(fr.weeks) == 8
    assert fr.weeks[0] == (date(2026, 11, 2), date(2026, 11, 8))
    assert fr.current_week == 5 and fr.elapsed_days == 31 and fr.elapsed_weeks == 5
    assert fr.status == "live" and fr.progress == round(31 / 56 * 100, 2)
    midterm, final = fr.marks
    assert (midterm.name, midterm.week, midterm.passed) == ("Midterm", 4, True)
    assert (final.week, final.passed) == (7, False)
    assert 0 < midterm.pct < final.pct < 100


def test_frame_before_and_after_the_season(gsoc):
    before = S.frame(gsoc, datetime(2026, 10, 1, tzinfo=IST))
    assert before.status == "upcoming" and before.elapsed_days == 0 and before.current_week is None
    after = S.frame(gsoc, datetime(2027, 2, 1, tzinfo=IST))
    assert after.status == "ended" and after.elapsed_days == 56 and after.progress == 100


def test_last_week_can_be_short():
    short = Season.objects.create(name="x", starts_on=date(2026, 11, 2), ends_on=date(2026, 11, 11))
    assert S.frame(short, NOW).weeks == [(date(2026, 11, 2), date(2026, 11, 8)),
                                         (date(2026, 11, 9), date(2026, 11, 11))]


# --- Member numbers --------------------------------------------------------------------------

def test_days_weeks_and_totals_are_deduplicated(gsoc):
    asha = make_student("asha")
    add(asha, "hackatime", at(date(2026, 11, 3), 10), 60)               # week 1
    add(asha, "chatgpt", at(date(2026, 11, 3), 10, 30), 60, ref="a")    # overlaps by 30 min
    add(asha, "codex", at(date(2026, 11, 20), 9), 240, ref="b")         # week 3, 4 h
    add(asha, "codex", at(date(2026, 11, 21), 9), 240, kind="agent", ref="c")   # never counts
    fr, [row] = S.members(gsoc, NOW)
    assert row.total == 330 * M
    assert row.by_group == {"editor": 60 * M, "chat": 60 * M, "agent": 240 * M}
    day = row.days[1]
    assert (day.start, day.total, day.level) == (date(2026, 11, 3), 90 * M, 3)
    assert row.days[18].level == 4                                      # 4 h day
    assert [w.total for w in row.weeks[:3]] == [90 * M, timedelta(), 240 * M]
    assert row.active_weeks == 2
    assert row.weeks[5].future and not row.weeks[4].future


def test_interval_across_ist_midnight_splits_into_two_days(gsoc):
    asha = make_student("asha")
    add(asha, "hackatime", at(date(2026, 11, 10), 23, 30), 60)          # 23:30 → 00:30 IST
    _, [row] = S.members(gsoc, NOW)
    assert row.days[8].total == 30 * M and row.days[9].total == 30 * M


def test_window_is_the_season_up_to_now(gsoc):
    asha = make_student("asha")
    add(asha, "hackatime", at(date(2026, 11, 1), 23, 30), 60)           # starts before season
    add(asha, "chatgpt", at(date(2026, 12, 2), 17, 30), 60, ref="f")    # runs past "now"
    _, [row] = S.members(gsoc, NOW)
    assert row.total == 60 * M                                          # 30 + 30 inside


def test_trend_compares_last_seven_days_with_the_seven_before(gsoc):
    asha = make_student("asha")
    add(asha, "hackatime", at(date(2026, 12, 1)), 90)                   # in last 7
    add(asha, "hackatime", at(date(2026, 11, 24)), 30, ref="p")         # in the 7 before
    _, [row] = S.members(gsoc, NOW)
    assert (row.last7, row.prev7) == (90 * M, 30 * M)


def test_season_prs_are_created_or_merged_in_season(gsoc):
    asha = make_student("asha")
    repo = asha.repos.get()
    def pr(n, created, merged=None):
        PullRequest.objects.create(repo=repo, number=n, title=f"t{n}", state="merged" if merged else "open",
                                   url=f"https://github.com/org/asha/pull/{n}",
                                   created_at=created, merged_at=merged)
    pr(1, at(date(2026, 11, 10)))                                       # in season
    pr(2, at(date(2026, 10, 1)), merged=at(date(2026, 11, 5)))          # merged in season
    pr(3, at(date(2026, 10, 1)))                                        # before: not shown
    _, [row] = S.members(gsoc, NOW)
    assert [p.number for p in row.prs] == [1, 2] and row.merged == 1
    assert (row.weeks[1].opened, row.weeks[0].merged) == (1, 1)     # 10 Nov / 5 Nov


def test_members_are_alphabetical_and_consented_only(gsoc):
    for name in ["zara", "Asha", "ben"]:
        make_student(name)
    make_student("ghost", consented=False)
    _, rows = S.members(gsoc, NOW)
    assert [r.student.github_username for r in rows] == ["Asha", "ben", "zara"]


def test_query_count_does_not_grow_with_members(gsoc, django_assert_max_num_queries):
    for name in "abcdefgh":
        student = make_student(name)
        add(student, "hackatime", at(date(2026, 11, 3)), 30)
    with django_assert_max_num_queries(8):
        S.members(gsoc, NOW)


# --- Pages ------------------------------------------------------------------------------------

@pytest.fixture
def viewer(client, monkeypatch):
    monkeypatch.setattr("web.views.timezone.now", lambda: NOW)
    client.force_login(make_student("viewer").user)
    return client


def test_season_page_needs_login_and_consent(client):
    assert client.get("/dashboard/season/").url.startswith("/dashboard/sign-in/")
    ghost = make_student("ghost", consented=False)
    client.force_login(ghost.user)
    assert client.get("/dashboard/season/").url == "/dashboard/privacy/"


def test_season_page_without_a_season_explains_itself(viewer):
    html = unescape(viewer.get("/dashboard/season/").content.decode())
    assert "No season set up yet" in html


def test_season_page(viewer, gsoc):
    add(make_student("asha"), "hackatime", at(date(2026, 11, 3)), 90)
    html = unescape(viewer.get("/dashboard/season/").content.decode())
    assert "GSoC 2026" in html and "Week 5 of 8" in html and "Midterm" in html
    assert html.index(">asha</a>") < html.index(">viewer</a>")
    assert "/dashboard/students/asha/" in html
    assert "Self-reported engagement signals, not verified productive hours." in html


def test_member_page_has_the_season_section(viewer, gsoc):
    add(make_student("asha"), "hackatime", at(date(2026, 11, 3)), 90)
    html = unescape(viewer.get("/dashboard/students/asha/").content.decode())
    assert "Season so far" in html and "GSoC 2026" in html


def test_member_page_without_a_season_still_works(viewer):
    make_student("asha")
    response = viewer.get("/dashboard/students/asha/")
    assert response.status_code == 200 and "Season so far" not in response.content.decode()
