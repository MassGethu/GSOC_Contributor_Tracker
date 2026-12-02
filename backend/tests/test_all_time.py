"""J3 (#43): past seasons can be opened, and an All time view per member and for the group."""
from datetime import date, datetime, timedelta

import pytest
from django.contrib.auth import get_user_model

from core.intervals import IST
from tracker.models import ActivityInterval, PullRequest, Season, Student, TrackedRepo
from web import lifetime
from web import season as seasons

pytestmark = pytest.mark.django_db
M = timedelta(minutes=1)
NOW = datetime(2026, 12, 2, 18, 0, tzinfo=IST)          # a Wednesday


def at(d: date, hh=10, mm=0):
    return datetime(d.year, d.month, d.day, hh, mm, tzinfo=IST)


def make_student(name, consented=True):
    user = get_user_model().objects.create_user(username=name)
    student = Student.objects.create(user=user, github_username=name,
                                     consented_at=NOW if consented else None)
    TrackedRepo.objects.create(student=student, full_name=f"org/{name}", hackatime_project="p")
    return student


def add(student, source, start, minutes, kind="human"):
    ActivityInterval.objects.create(student=student, repo=student.repos.first(), source=source,
                                    kind=kind, start=start, end=start + minutes * M,
                                    ref=f"{source}{start:%y%m%d%H%M}".ljust(64, "x"))


@pytest.fixture
def two_seasons():
    old = Season.objects.create(name="GSoC 2025", starts_on=date(2025, 5, 5), ends_on=date(2025, 8, 31))
    new = Season.objects.create(name="GSoC 2026", starts_on=date(2026, 11, 2), ends_on=date(2026, 12, 27))
    return old, new


@pytest.fixture
def asha():
    s = make_student("asha")
    add(s, "hackatime", at(date(2025, 6, 2)), 60)                 # Mon, in GSoC 2025
    add(s, "chatgpt", at(date(2025, 6, 2), 10, 30), 60)           # overlaps the editor by 30 min
    add(s, "codex", at(date(2025, 6, 4)), 20)                     # same week; total 1 h 50 m
    add(s, "codex", at(date(2025, 6, 5)), 300, kind="agent")      # agent time: never counted
    add(s, "hackatime", at(date(2026, 11, 30)), 25)               # this week, under 30 min
    repo = s.repos.first()
    PullRequest.objects.create(repo=repo, number=1, title="a", url="https://github.com/org/asha/pull/1",
                               state="merged", created_at=at(date(2025, 6, 3)), merged_at=at(date(2025, 6, 9)))
    PullRequest.objects.create(repo=repo, number=2, title="b", url="https://github.com/org/asha/pull/2",
                               state="open", created_at=at(date(2026, 11, 30)))
    return s


def test_all_time_total_is_the_union_never_the_sum(asha):
    life = lifetime.member(asha, NOW)
    assert life.total == 135 * M                                  # 90 + 20 + 25: overlap counted once
    assert life.by_group == {"editor": 85 * M, "chat": 60 * M, "agent": 20 * M}
    assert sum(life.by_group.values(), timedelta()) > life.total
    assert life.first_active == date(2025, 6, 2)
    assert (life.opened, life.merged) == (2, 1)


def test_active_weeks_are_calendar_weeks_with_30_minutes(asha):
    life = lifetime.member(asha, NOW)
    assert life.active_weeks == 1                                 # June 2025 yes, this week 25 min no
    assert life.weeks == (date(2026, 11, 30) - date(2025, 6, 2)).days // 7 + 1


def test_a_member_with_nothing_yet():
    life = lifetime.member(make_student("new"), NOW)
    assert (life.total, life.active_weeks, life.weeks, life.first_active) == (timedelta(), 0, 0, None)


def test_a_season_link_picks_that_season_else_the_current(two_seasons):
    old, new = two_seasons
    assert seasons.chosen(str(old.pk), NOW) == old
    assert seasons.chosen("999", NOW) == new and seasons.chosen("x", NOW) == new
    assert seasons.chosen(None, NOW) == new


@pytest.fixture
def signed_in(client, monkeypatch, asha):
    monkeypatch.setattr("web.views.timezone.now", lambda: NOW)
    client.force_login(asha.user)
    return client


def test_both_seasons_can_be_opened(signed_in, two_seasons):
    old, new = two_seasons
    html = signed_in.get(f"/dashboard/season/?season={old.pk}").content.decode()
    assert "<h1>GSoC 2025</h1>" in html and "Ended" in html and "1 h 50 m" in html
    assert f'href="/dashboard/season/?season={old.pk}" aria-current="page"' in html
    assert f'/dashboard/students/asha/?season={old.pk}#season' in html
    html = signed_in.get("/dashboard/season/").content.decode()
    assert "<h1>GSoC 2026</h1>" in html and "25 m" in html
    assert 'href="/dashboard/season/?season=all"' in html


def test_the_all_time_page(signed_in, two_seasons):
    make_student("bilal")
    make_student("hidden", consented=False)
    html = signed_in.get("/dashboard/season/?season=all").content.decode()
    assert "<h1>All time</h1>" in html and "2 h 15 m" in html
    assert html.index(">asha<") < html.index(">bilal<") and ">hidden<" not in html
    assert 'href="/dashboard/season/?season=all" aria-current="page"' in html


def test_all_time_works_before_any_season(signed_in):
    html = signed_in.get("/dashboard/season/").content.decode()
    assert "No season set up yet" in html and "?season=all" in html
    assert "<h1>All time</h1>" in signed_in.get("/dashboard/season/?season=all").content.decode()


def test_member_page_has_all_time_and_follows_the_season_link(signed_in, two_seasons):
    old, _ = two_seasons
    html = signed_in.get("/dashboard/students/asha/").content.decode()
    assert 'id="all-time"' in html and "Since 2 Jun 2025" in html and "2 h 15 m" in html
    assert "GSoC 2026 ·" in html
    html = signed_in.get(f"/dashboard/students/asha/?season={old.pk}").content.decode()
    assert "GSoC 2025 ·" in html and "ended 31 Aug" in html
