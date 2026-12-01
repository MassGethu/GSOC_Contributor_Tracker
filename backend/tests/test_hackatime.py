"""B4: Hackatime client and the day-by-day sync. No real network: `requests` is faked."""
from datetime import UTC, date, datetime, timedelta

import pytest
import requests
from django.contrib.auth import get_user_model

from core.intervals import IST
from tracker import hackatime
from tracker.hackatime_sync import (
    day_intervals, day_ref, days_to_sync, ist_day_bounds, sync_day, sync_student)
from tracker.models import ActivityInterval, Student, TrackedRepo

# 2 Dec 2026, 15:00 IST
NOW = datetime(2026, 12, 2, 9, 30, tzinfo=UTC)
DAY = date(2026, 12, 2)


class FakeResponse:
    def __init__(self, status=200, payload=None, raises=None):
        self.status_code, self._payload, self._raises = status, payload, raises

    def json(self):
        if self._raises:
            raise self._raises
        return self._payload


def ist(day, hh, mm, ss=0):
    return datetime(day.year, day.month, day.day, hh, mm, ss, tzinfo=IST)


def beat(ts, project="kolibri"):
    return {"time": ts.timestamp(), "project": project, "entity": "x.py"}


class FakeHackatime:
    """Answers GET /api/v1/my/heartbeats from a list, filtered to the window."""

    def __init__(self, beats=(), status=200):
        self.beats, self.status, self.calls = list(beats), status, []

    def get(self, url, params=None, headers=None, timeout=None):
        self.calls.append((url, params, headers, timeout))
        start = datetime.fromisoformat(params["start_time"])
        end = datetime.fromisoformat(params["end_time"])
        rows = [b for b in self.beats if start.timestamp() <= b["time"] < end.timestamp()]
        return FakeResponse(self.status, {"heartbeats": rows, "total_seconds": 0})


@pytest.fixture
def fake(monkeypatch):
    server = FakeHackatime()
    monkeypatch.setattr(hackatime.requests, "get", server.get)
    return server


@pytest.fixture
def student(db):
    user = get_user_model().objects.create_user(username="asha")
    student = Student.objects.create(user=user, github_username="asha",
                                     consented_at=NOW, hackatime_access_token="tok-123")
    TrackedRepo.objects.create(student=student, full_name="learningequality/kolibri",
                               hackatime_project="kolibri")
    return student


def rows(student):
    return list(ActivityInterval.objects.filter(student=student, source="hackatime")
                .order_by("start").values_list("start", "end"))


# --- Client -------------------------------------------------------------------------------

def test_heartbeats_sends_bearer_token_and_utc_window(fake):
    start, end = ist_day_bounds(DAY)
    hackatime.heartbeats("tok-123", start, end)
    url, params, headers, timeout = fake.calls[0]
    assert url == "https://hackatime.hackclub.com/api/v1/my/heartbeats"
    assert params == {"start_time": "2026-12-01T18:30:00Z", "end_time": "2026-12-02T18:30:00Z"}
    assert headers["Authorization"] == "Bearer tok-123"
    assert timeout


def test_heartbeats_skips_malformed_rows(monkeypatch):
    start, end = ist_day_bounds(DAY)
    good = ist(DAY, 10, 0)
    payload = [beat(good), {"time": "soon", "project": "kolibri"}, {"time": True, "project": "k"},
               {"project": "kolibri"}, {"time": good.timestamp()}, "junk",
               {"time": good.timestamp(), "project": ""}, {"time": 1e300, "project": "kolibri"},
               beat(end)]                                   # outside the window
    monkeypatch.setattr(hackatime.requests, "get",
                        lambda *a, **k: FakeResponse(200, {"heartbeats": payload}))
    assert hackatime.heartbeats("t", start, end) == [(good.astimezone(UTC), "kolibri")]


@pytest.mark.parametrize("status", [401, 403])
def test_rejected_token_is_an_auth_error(fake, status):
    fake.status = status
    with pytest.raises(hackatime.HackatimeAuthError):
        hackatime.heartbeats("t", *ist_day_bounds(DAY))


@pytest.mark.parametrize("response", [
    FakeResponse(500, {}), FakeResponse(200, {"oops": []}), FakeResponse(200, None),
    FakeResponse(200, raises=ValueError("not json")), FakeResponse(200, {"heartbeats": "x"})])
def test_bad_responses_are_hackatime_errors(monkeypatch, response):
    monkeypatch.setattr(hackatime.requests, "get", lambda *a, **k: response)
    with pytest.raises(hackatime.HackatimeError):
        hackatime.heartbeats("t", *ist_day_bounds(DAY))


def test_network_failure_is_a_hackatime_error(monkeypatch):
    def boom(*a, **k):
        raise requests.ConnectionError("down")
    monkeypatch.setattr(hackatime.requests, "get", boom)
    with pytest.raises(hackatime.HackatimeError):
        hackatime.heartbeats("t", *ist_day_bounds(DAY))


def test_pkce_challenge_matches_rfc7636_example():
    # RFC 7636 appendix B (public test vector)
    rfc_verifier = "dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk"
    assert hackatime.pkce_challenge(rfc_verifier) == "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM"
    verifier, challenge = hackatime.new_pkce_pair()
    assert 43 <= len(verifier) <= 128
    assert challenge == hackatime.pkce_challenge(verifier)


def test_exchange_code_posts_pkce_verifier(monkeypatch, settings):
    settings.HACKATIME_OAUTH_CLIENT_ID, settings.HACKATIME_OAUTH_CLIENT_SECRET = "cid", "sec"
    sent = {}

    def post(url, data=None, timeout=None):
        sent.update(url=url, data=data)
        return FakeResponse(200, {"access_token": "new-token", "token_type": "Bearer"})
    monkeypatch.setattr(hackatime.requests, "post", post)
    assert hackatime.exchange_code("the-code", "https://x/cb/", "verifier") == "new-token"
    assert sent["url"].endswith("/oauth/token")
    assert sent["data"]["code_verifier"] == "verifier"
    assert sent["data"]["grant_type"] == "authorization_code"


@pytest.mark.parametrize("response", [FakeResponse(400, {}), FakeResponse(200, {"x": 1}),
                                      FakeResponse(200, {"access_token": ""})])
def test_failed_exchange_raises(monkeypatch, response):
    monkeypatch.setattr(hackatime.requests, "post", lambda *a, **k: response)
    with pytest.raises(hackatime.HackatimeError):
        hackatime.exchange_code("c", "https://x/cb/", "v")


def test_revoke_never_raises(monkeypatch, settings):
    settings.HACKATIME_OAUTH_CLIENT_ID, settings.HACKATIME_OAUTH_CLIENT_SECRET = "cid", "sec"

    def boom(*a, **k):
        raise requests.Timeout()
    monkeypatch.setattr(hackatime.requests, "post", boom)
    hackatime.revoke("tok")   # no exception


# --- Which days ---------------------------------------------------------------------------

def test_first_sync_backfills_seven_days():
    days = days_to_sync(None, NOW)
    assert days[0] == DAY - timedelta(days=6) and days[-1] == DAY and len(days) == 7


def test_later_syncs_redo_yesterday_and_today():
    assert days_to_sync(NOW - timedelta(hours=1), NOW) == [DAY - timedelta(days=1), DAY]


def test_days_use_ist_not_utc():
    # 19:00 UTC on 1 Dec is already 00:30 IST on 2 Dec
    assert days_to_sync(None, datetime(2026, 12, 1, 19, 0, tzinfo=UTC))[-1] == DAY


def test_long_gap_is_capped_at_fourteen_days():
    days = days_to_sync(NOW - timedelta(days=60), NOW)
    assert len(days) == 14 and days[-1] == DAY


# --- Turning heartbeats into rows ---------------------------------------------------------

def test_day_intervals_use_the_shared_rule():
    events = [ist(DAY, 10, 0), ist(DAY, 10, 4), ist(DAY, 10, 20)]
    assert day_intervals(events, DAY) == [(ist(DAY, 10, 0), ist(DAY, 10, 6)),
                                          (ist(DAY, 10, 20), ist(DAY, 10, 22))]


def test_day_intervals_stop_at_ist_midnight():
    blocks = day_intervals([ist(DAY, 23, 59)], DAY)
    assert blocks == [(ist(DAY, 23, 59), ist(DAY + timedelta(days=1), 0, 0))]


def test_sync_day_writes_only_the_registered_project(student, fake):
    fake.beats = [beat(ist(DAY, 10, 0)), beat(ist(DAY, 10, 3)),
                  beat(ist(DAY, 11, 0), project="secret-side-project"),
                  beat(ist(DAY, 12, 0), project="KOLIBRI")]          # case-insensitive
    assert sync_day(student, DAY) == 2
    assert rows(student) == [(ist(DAY, 10, 0), ist(DAY, 10, 5)), (ist(DAY, 12, 0), ist(DAY, 12, 2))]
    row = ActivityInterval.objects.first()
    assert (row.kind, row.ref) == ("human", day_ref("kolibri", DAY))


def test_resync_replaces_the_day_instead_of_adding(student, fake):
    fake.beats = [beat(ist(DAY, 10, 0)), beat(ist(DAY, 10, 3))]
    sync_day(student, DAY)
    fake.beats += [beat(ist(DAY, 10, 7)), beat(ist(DAY, 10, 11))]   # the session went on
    sync_day(student, DAY)
    assert rows(student) == [(ist(DAY, 10, 0), ist(DAY, 10, 13))]  # one block, not two


def test_resync_leaves_other_sources_and_days_alone(student, fake):
    repo = student.repos.get()
    other_day = ist(DAY - timedelta(days=1), 9, 0)
    ActivityInterval.objects.create(student=student, repo=repo, source="hackatime", kind="human",
                                    start=other_day, end=other_day + timedelta(minutes=5), ref="a" * 64)
    ActivityInterval.objects.create(student=student, repo=repo, source="codex", kind="human",
                                    start=ist(DAY, 10, 0), end=ist(DAY, 10, 5), ref="b" * 64)
    sync_day(student, DAY)      # no heartbeats today
    assert ActivityInterval.objects.count() == 2


def test_sync_day_handles_several_repos(student, fake):
    TrackedRepo.objects.create(student=student, full_name="org/second", hackatime_project="second")
    fake.beats = [beat(ist(DAY, 10, 0)), beat(ist(DAY, 14, 0), project="second")]
    sync_day(student, DAY)
    assert sorted(ActivityInterval.objects.values_list("repo__full_name", flat=True)) == [
        "learningequality/kolibri", "org/second"]


# --- Whole student --------------------------------------------------------------------------

def test_sync_student_records_last_synced(student, fake):
    fake.beats = [beat(ist(DAY, 10, 0))]
    result = sync_student(student, now=NOW)
    student.refresh_from_db()
    assert student.hackatime_last_synced == NOW
    assert (result.days, result.intervals) == (7, 1)
    assert len(fake.calls) == 7            # one request per day, not per repo


def test_rejected_token_disconnects_and_keeps_data(student, fake):
    repo = student.repos.get()
    ActivityInterval.objects.create(student=student, repo=repo, source="hackatime", kind="human",
                                    start=ist(DAY, 9, 0), end=ist(DAY, 9, 5), ref="a" * 64)
    fake.status = 401
    assert sync_student(student, now=NOW).disconnected
    student.refresh_from_db()
    assert student.hackatime_access_token is None and student.hackatime_last_synced is None
    assert ActivityInterval.objects.count() == 1


def test_outage_leaves_last_synced_for_a_retry(student, fake):
    fake.status = 502
    with pytest.raises(hackatime.HackatimeError):
        sync_student(student, now=NOW)
    student.refresh_from_db()
    assert student.hackatime_last_synced is None
    assert student.hackatime_access_token == "tok-123"


def test_students_without_token_or_repo_are_skipped(student, fake):
    student.repos.all().delete()
    assert sync_student(student, now=NOW).days == 0
    assert fake.calls == []


# --- Management command -------------------------------------------------------------------

def run_command(*args):
    from io import StringIO

    from django.core.management import call_command
    out, err = StringIO(), StringIO()
    call_command("sync_hackatime", *args, stdout=out, stderr=err)
    return out.getvalue(), err.getvalue()


def test_command_syncs_connected_students(student, fake):
    fake.beats = [beat(datetime.now(IST).replace(microsecond=0) - timedelta(minutes=30))]
    out, _ = run_command()
    assert "asha: 7 days, 1 intervals" in out
    assert "tok-123" not in out


def test_command_skips_unconnected_and_unconsented(student, fake):
    student.consented_at = None
    student.save()
    out, _ = run_command()
    assert fake.calls == [] and "0 synced" in out


def test_command_keeps_going_and_fails_loudly(student, fake, monkeypatch):
    from django.core.management.base import CommandError
    user = get_user_model().objects.create_user(username="bilal")
    other = Student.objects.create(user=user, github_username="bilal", consented_at=NOW,
                                   hackatime_access_token="tok-b")
    TrackedRepo.objects.create(student=other, full_name="b/thing", hackatime_project="thing")

    real_get = fake.get

    def flaky(url, params=None, headers=None, timeout=None):
        if headers["Authorization"] == "Bearer tok-123":
            return FakeResponse(503, {})
        return real_get(url, params, headers, timeout)
    monkeypatch.setattr(hackatime.requests, "get", flaky)
    with pytest.raises(CommandError):
        run_command()
    other.refresh_from_db()
    assert other.hackatime_last_synced is not None      # bilal still synced


def test_command_can_target_one_student(student, fake):
    out, _ = run_command("nobody")
    assert fake.calls == [] and "0 synced" in out


def test_command_survives_an_unexpected_error(student, fake, monkeypatch):
    from django.core.management.base import CommandError

    from tracker.management.commands import sync_hackatime as command

    def broken(student):
        raise RuntimeError("bug")
    monkeypatch.setattr(command, "sync_student", broken)
    with pytest.raises(CommandError, match="1 student"):
        run_command()
