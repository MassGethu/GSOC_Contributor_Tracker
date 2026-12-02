"""Mentor dashboard Phase 2, part A: B3 (the season view as the cohort heatmap) and the C4
check (doc summaries on the student file are read-only facts)."""
from datetime import UTC, date, datetime, timedelta

import pytest
from django.contrib.auth import get_user_model

from tracker.models import (ActivityInterval, Document, Mentor, PullRequest, Season, Student,
                            TrackedRepo)

pytestmark = pytest.mark.django_db
NOW = datetime(2026, 12, 2, 12, tzinfo=UTC)
SEASON = "/dashboard/season/"


@pytest.fixture(autouse=True)
def frozen(monkeypatch):
    monkeypatch.setattr("web.views.timezone.now", lambda: NOW)
    monkeypatch.setattr("web.mentor_views.timezone.now", lambda: NOW)


@pytest.fixture
def season():
    return Season.objects.create(name="GSoC 2027 prep", starts_on=date(2026, 11, 2),
                                 ends_on=date(2027, 1, 31))


def make(name):
    user = get_user_model().objects.create_user(username=name)
    student = Student.objects.create(user=user, github_username=name, consented_at=NOW - timedelta(days=60))
    TrackedRepo.objects.create(student=student, full_name=f"org/{name}", hackatime_project="p")
    return student


def work(student, start, hours, kind="human"):
    ActivityInterval.objects.create(student=student, repo=student.repos.first(), source="hackatime",
                                    kind=kind, start=start, end=start + timedelta(hours=hours),
                                    ref=f"{student}{start:%m%d%H}{kind}".ljust(64, "x"))


# --- B3: the season view is the cohort heatmap -------------------------------------------------

def test_each_past_week_links_to_that_members_seven_days_and_says_its_value(client, season):
    asha = make("asha")
    work(asha, datetime(2026, 11, 10, 6, tzinfo=UTC), 4)                   # season week 2
    work(asha, datetime(2026, 11, 11, 6, tzinfo=UTC), 9, kind="agent")     # agent time never counts
    client.force_login(asha.user)
    html = client.get(SEASON).content.decode()
    assert 'href="/dashboard/students/asha/?week=2026-11-09#days"' in html
    assert "asha, week 2, 9 Nov to 15 Nov: 4 h 00 m" in html
    assert 'href="/dashboard/students/asha/?week=2026-12-07#days"' not in html   # future: no link
    page = client.get("/dashboard/students/asha/?week=2026-11-09").content.decode()
    assert "4 h 00 m" in page


def test_mentors_get_my_students_and_everyone_on_the_season_view(client, season):
    asha = make("asha")
    make("bilal")
    senior = make("senior")
    Mentor.objects.create(github_username="senior").students.add(asha)
    client.force_login(senior.user)
    mine = client.get(f"{SEASON}?season={season.pk}").content.decode()
    assert "My students" in mine and ">asha</a>" in mine and ">bilal</a>" not in mine
    everyone = client.get(f"{SEASON}?season={season.pk}&all=1").content.decode()
    assert ">asha</a>" in everyone and ">bilal</a>" in everyone


def test_students_and_unlinked_mentors_see_everyone_without_a_switch(client, season):
    asha = make("asha")
    make("bilal")
    for viewer in (asha.user, get_user_model().objects.create_user(username="t", is_staff=True)):
        client.force_login(viewer)
        html = client.get(f"{SEASON}?all=1").content.decode()
        assert ">asha</a>" in html and ">bilal</a>" in html and "My students" not in html


# --- C4: doc summaries on the student file ------------------------------------------------------

def test_student_file_states_missing_docs_plainly_and_never_fetches(client, monkeypatch):
    def no_network(*args, **kwargs):
        raise AssertionError("a page view must never call Google or Groq")
    monkeypatch.setattr("web.documents.requests.get", no_network)
    monkeypatch.setattr("web.summaries.requests.post", no_network)

    bilal = make("bilal")
    repo = bilal.repos.first()
    documented = PullRequest.objects.create(repo=repo, number=1, title="Cache", url="https://github.com/o/r/pull/1",
                                            state="open", created_at=NOW - timedelta(days=3))
    PullRequest.objects.create(repo=repo, number=2, title="Retry", url="https://github.com/o/r/pull/2",
                               state="open", created_at=NOW - timedelta(days=2))
    Document.objects.create(student=bilal, pull_request=documented, title="Cache notes",
                            google_id="d" * 30)                          # not summarised yet
    client.force_login(get_user_model().objects.create_user(username="t", is_staff=True))
    html = client.get("/dashboard/mentor/students/bilal/").content.decode()
    assert html.count("No documentation linked") == 1
    assert 'class="meta pr-nodoc"' in html                               # a fact, not a warning
    assert "No AI summary yet." in html
    from web import mentor
    entry = mentor.cohort(NOW)[0]
    assert {r.kind for r in entry.reasons} <= set(mentor.WEIGHTS)      # a missing doc is never a reason
    assert client.get("/dashboard/mentor/").status_code == 200
