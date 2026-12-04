"""J1 (#41): the journey timeline: every first, in order, on the right IST day."""
import re
from datetime import UTC, date, datetime, timedelta

import pytest
from django.contrib.auth import get_user_model

from tracker.models import (ActivityInterval, Document, Milestone, PullRequest, Season, Student,
                            TrackedRepo)
from web import journey

pytestmark = pytest.mark.django_db
NOW = datetime(2026, 7, 20, 12, tzinfo=UTC)


def interval(student, repo, source, start, minutes=30, kind="human"):
    ActivityInterval.objects.create(student=student, repo=repo, source=source, kind=kind, start=start,
                                    end=start + timedelta(minutes=minutes),
                                    ref=f"{source}{start:%m%d%H%M}".ljust(64, "x"))


@pytest.fixture
def seeded():
    user = get_user_model().objects.create_user(username="asha")
    student = Student.objects.create(user=user, github_username="asha",
                                     consented_at=datetime(2026, 5, 1, 4, tzinfo=UTC))
    repo = TrackedRepo.objects.create(student=student, full_name="org/kolibri", hackatime_project="k")
    # 19:00 UTC on 2 May is 00:30 IST on 3 May: the editor "first" is an IST-day 3 May event.
    interval(student, repo, "hackatime", datetime(2026, 5, 2, 19, tzinfo=UTC))
    interval(student, repo, "hackatime", datetime(2026, 6, 1, 9, tzinfo=UTC))
    interval(student, repo, "chatgpt", datetime(2026, 5, 10, 9, tzinfo=UTC))
    interval(student, repo, "gemini", datetime(2026, 5, 8, 9, tzinfo=UTC))        # earlier chat source
    interval(student, repo, "codex", datetime(2026, 5, 4, 9, tzinfo=UTC), kind="agent")  # agent time: ignored
    interval(student, repo, "claude_code", datetime(2026, 5, 20, 9, tzinfo=UTC))
    PullRequest.objects.create(repo=repo, number=12, title="Second", url="https://github.com/org/kolibri/pull/12",
                               state="open", created_at=datetime(2026, 6, 10, tzinfo=UTC))
    PullRequest.objects.create(repo=repo, number=9, title="Fix sync", url="https://github.com/org/kolibri/pull/9",
                               state="merged", created_at=datetime(2026, 5, 25, tzinfo=UTC),
                               merged_at=datetime(2026, 6, 2, tzinfo=UTC))
    Document.objects.create(student=student, title="Notes on #9", google_id="d" * 30)
    Document.objects.filter(student=student).update(added_at=datetime(2026, 6, 3, tzinfo=UTC))
    season = Season.objects.create(name="GSoC 2026", starts_on=date(2026, 5, 8), ends_on=date(2026, 8, 31))
    Milestone.objects.create(season=season, name="Midterm", on=date(2026, 7, 14))
    Milestone.objects.create(season=season, name="Final", on=date(2026, 8, 25))
    return student, season


def test_journey_in_order_with_ist_days(seeded):
    student, season = seeded
    got = [(e.on, e.title, e.upcoming) for e in journey.events(student, NOW, season)]
    assert got == [
        (date(2026, 5, 1), "Joined the tracker", False),
        (date(2026, 5, 3), "First editor time", False),
        (date(2026, 5, 8), "GSoC 2026 began", False),
        (date(2026, 5, 8), "First AI chat time", False),
        (date(2026, 5, 20), "First coding-agent session", False),
        (date(2026, 5, 25), "First pull request", False),
        (date(2026, 6, 2), "First merged pull request", False),
        (date(2026, 6, 3), "First documentation", False),
        (date(2026, 7, 14), "Midterm", False),
        (date(2026, 8, 25), "Final", True),
        (date(2026, 8, 31), "GSoC 2026 ends", True),
    ]


def test_firsts_link_to_the_pr_and_the_doc(seeded):
    student, season = seeded
    by_kind = {e.kind: e for e in journey.events(student, NOW, season)}
    assert by_kind["pr"].url.endswith("/pull/9") and "Fix sync" in by_kind["pr"].detail
    assert by_kind["merge"].url.endswith("/pull/9")
    assert by_kind["doc"].url.startswith("https://docs.google.com/document/d/")


def test_a_new_member_has_just_the_join_and_no_season(seeded):
    user = get_user_model().objects.create_user(username="new")
    student = Student.objects.create(user=user, github_username="new", consented_at=NOW)
    assert [(e.kind, e.on) for e in journey.events(student, NOW)] == [("joined", date(2026, 7, 20))]


def test_member_page_shows_the_journey(client, monkeypatch, seeded):
    student, season = seeded
    monkeypatch.setattr("web.views.timezone.now", lambda: NOW)    # pages see the test's clock
    client.force_login(student.user)
    html = client.get("/dashboard/students/asha/").content.decode()
    assert "Journey" in html and "Day 81 since joining" in html
    past, ahead = html.split('aria-label="Today"')
    assert "First merged pull request" in past and "Midterm" in past
    assert "Final" in ahead and "GSoC 2026 ends" in ahead


def test_past_steps_are_numbered_in_order_and_upcoming_ones_are_not(client, monkeypatch, seeded):
    student, season = seeded
    monkeypatch.setattr("web.views.timezone.now", lambda: NOW)
    client.force_login(student.user)
    html = client.get("/dashboard/students/asha/").content.decode()
    past, ahead = html.split('aria-label="Today"')
    numbers = re.findall(r'<span class="j-dot" aria-hidden="true">(\d+)</span>', past)
    assert numbers == [str(n) for n in range(1, len(numbers) + 1)] and len(numbers) >= 5
    assert not re.search(r'class="j-dot" aria-hidden="true">\d', ahead)
    assert "data-journey" in html                       # the sideways-scrolling wrapper
