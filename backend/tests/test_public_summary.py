"""B6: GET /api/v1/public/summary/ — aggregates only, cached, CORS for the club site only."""
from datetime import datetime, timedelta

import pytest
from django.contrib.auth import get_user_model
from django.core.cache import cache

from core.intervals import IST
from tracker.models import ActivityInterval, PullRequest, Student, TrackedRepo

pytestmark = pytest.mark.django_db
URL = "/api/v1/public/summary/"
NOW = datetime(2026, 12, 2, 18, 0, tzinfo=IST)
M = timedelta(minutes=1)
KEYS = {"window_days", "members", "active_members", "total_effort_hours", "prs_opened",
        "prs_merged", "orgs", "updated_at"}


@pytest.fixture(autouse=True)
def clock_and_cache(monkeypatch):
    monkeypatch.setattr("django.utils.timezone.now", lambda: NOW)
    cache.clear()
    yield
    cache.clear()


def make_student(name, repo, consented=True, prs=()):
    user = get_user_model().objects.create_user(username=name)
    student = Student.objects.create(user=user, github_username=name,
                                     consented_at=NOW if consented else None)
    tracked = TrackedRepo.objects.create(student=student, full_name=repo, hackatime_project="p")
    for number, created, state, merged in prs:
        PullRequest.objects.create(repo=tracked, number=number, title="t", state=state,
                                   url=f"https://github.com/{repo}/pull/{number}",
                                   created_at=created, merged_at=merged)
    return student


def add(student, source, start, minutes, kind="human", ref="r"):
    ActivityInterval.objects.create(student=student, repo=student.repos.first(), source=source,
                                    kind=kind, start=start, end=start + minutes * M,
                                    ref=(ref * 64)[:64])


def pr(number, created, state="open", merged=None):
    return number, created, state, merged


def test_no_login_needed_and_shape_is_exact(client):
    response = client.get(URL)
    assert response.status_code == 200
    assert set(response.json()) == KEYS
    assert response.json()["window_days"] == 7


def test_aggregates(client):
    asha = make_student("asha", "learningequality/kolibri", prs=[
        pr(1, NOW - timedelta(days=1)),                                        # opened this week
        pr(2, NOW - timedelta(days=3), "merged", NOW - timedelta(days=2)),     # opened + merged
        pr(3, NOW - timedelta(days=20), "merged", NOW - timedelta(days=1)),    # only merged
        pr(4, NOW - timedelta(days=20)),                                       # neither
    ])
    ben = make_student("ben", "learningequality/studio")
    make_student("cy", "solo-org/thing")
    make_student("ghost", "learningequality/x", consented=False)

    start = NOW - timedelta(hours=5)
    add(asha, "hackatime", start, 60)
    add(asha, "chatgpt", start + 30 * M, 60, ref="a")      # overlaps: 90 min deduped
    add(ben, "codex", start, 20)                           # under 30 min: not "active"
    add(ben, "claude_code", start, 120, kind="agent", ref="b")   # agent time never counts

    data = client.get(URL).json()
    assert data["members"] == 3                            # consented only
    assert data["active_members"] == 1                     # asha only (>= 30 min)
    assert data["total_effort_hours"] == round(110 / 60, 1)
    assert data["prs_opened"] == 2
    assert data["prs_merged"] == 2
    assert data["orgs"] == [{"name": "learningequality", "members": 2}]   # solo-org hidden
    assert data["updated_at"] == "2026-12-02T12:30:00Z"


def test_never_names_anyone(client):
    asha = make_student("asha-secret", "org/repo-secret")
    make_student("ben-secret", "org/other")
    add(asha, "hackatime", NOW - timedelta(hours=2), 60)
    body = client.get(URL).content.decode()
    assert "secret" not in body


def test_cached_for_ten_minutes(client):
    first = client.get(URL)
    make_student("late", "org/late")
    assert client.get(URL).json() == first.json()          # served from cache
    assert "max-age=600" in first["Cache-Control"] and "public" in first["Cache-Control"]
    cache.clear()
    assert client.get(URL).json()["members"] == 1


def test_read_only(client):
    assert client.post(URL, {}).status_code == 405


def test_cors_only_for_the_club_site(client, settings):
    settings.CORS_ALLOWED_ORIGINS = ["https://club.example"]
    ok = client.get(URL, HTTP_ORIGIN="https://club.example")
    assert ok["Access-Control-Allow-Origin"] == "https://club.example"
    other = client.get(URL, HTTP_ORIGIN="https://evil.example")
    assert "Access-Control-Allow-Origin" not in other
    # and no other API path is readable cross-origin
    assert "Access-Control-Allow-Origin" not in client.get(
        "/api/v1/me/repos/", HTTP_ORIGIN="https://club.example")


def test_ignores_a_session_cookie(client):
    """Public means public: a signed-in visitor gets the same aggregate, no CSRF/session use."""
    user = get_user_model().objects.create_user(username="someone")
    client.force_login(user)
    assert client.get(URL).status_code == 200
