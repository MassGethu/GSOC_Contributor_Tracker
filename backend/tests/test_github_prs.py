"""B5/B6: recent PRs from GitHub search, and the hourly command that stores them."""
from datetime import UTC, datetime

import pytest
import requests
from django.contrib.auth import get_user_model
from django.core.management import CommandError, call_command

from tracker import github_prs
from tracker.models import Student, TrackedRepo


class FakeResponse:
    def __init__(self, status_code=200, body=None):
        self.status_code, self._body = status_code, body

    def json(self):
        if isinstance(self._body, Exception):
            raise self._body
        return self._body


def item(number, state="open", merged_at=None, url=None):
    return {"number": number, "title": f"PR {number}", "state": state,
            "html_url": url or f"https://github.com/o/r/pull/{number}",
            "created_at": "2026-12-01T10:00:00Z",
            "pull_request": {"merged_at": merged_at}}


def serve(monkeypatch, response, seen=None):
    def get(url, **kwargs):
        if seen is not None:
            seen.append(kwargs)
        return response
    monkeypatch.setattr(github_prs.requests, "get", get)


def test_states_merged_at_and_query(monkeypatch):
    seen = []
    serve(monkeypatch, FakeResponse(body={"items": [
        item(3, "closed", merged_at="2026-12-02T09:00:00Z"), item(2, "open"), item(1, "closed"),
    ]}), seen)
    prs = github_prs.recent_prs("o/r", "asha")
    assert [(p["number"], p["state"], p["merged_at"]) for p in prs] == [
        (3, "merged", "2026-12-02T09:00:00Z"), (2, "open", None), (1, "closed", None)]
    assert seen[0]["params"]["q"] == "repo:o/r author:asha type:pr"


def test_drops_anything_not_a_github_pr_link(monkeypatch):
    serve(monkeypatch, FakeResponse(body={"items": [
        item(1, url="javascript:alert(1)"), item(2, url="https://evil.example/pull/2"),
        {**item(3), "number": "3"}, item(4)]}))
    assert [p["number"] for p in github_prs.recent_prs("o/r", "asha")] == [4]


def test_unknown_repo_or_user_is_empty(monkeypatch):
    serve(monkeypatch, FakeResponse(422))
    assert github_prs.recent_prs("o/gone", "asha") == []


@pytest.mark.parametrize("response", [FakeResponse(403), FakeResponse(body=ValueError()),
                                      FakeResponse(body={"nope": 1})])
def test_bad_responses_are_errors(monkeypatch, response):
    serve(monkeypatch, response)
    with pytest.raises(github_prs.GitHubError):
        github_prs.recent_prs("o/r", "asha")


def test_network_failure_is_an_error(monkeypatch):
    def boom(*a, **k):
        raise requests.ConnectionError("down")
    monkeypatch.setattr(github_prs.requests, "get", boom)
    with pytest.raises(github_prs.GitHubError):
        github_prs.recent_prs("o/r", "asha")


@pytest.mark.django_db
def test_command_keeps_old_prs_on_failure_and_exits_non_zero(monkeypatch):
    def make(name, consented=True):
        user = get_user_model().objects.create_user(username=name)
        student = Student.objects.create(user=user, github_username=name,
                                         consented_at=datetime(2026, 12, 1, tzinfo=UTC)
                                         if consented else None)
        return TrackedRepo.objects.create(student=student, full_name=f"o/{name}",
                                          hackatime_project="p", recent_prs=[{"old": True}])
    good, bad, ghost = make("good"), make("bad"), make("ghost", consented=False)

    def fake(full_name, user):
        if user == "bad":
            raise github_prs.GitHubError("rate limited")
        return [{"number": 1}]
    monkeypatch.setattr("tracker.management.commands.sync_github_prs.recent_prs", fake)

    with pytest.raises(CommandError):
        call_command("sync_github_prs")
    for repo in (good, bad, ghost):
        repo.refresh_from_db()
    assert good.recent_prs == [{"number": 1}] and good.prs_checked_at is not None
    assert bad.recent_prs == [{"old": True}] and bad.prs_checked_at is None
    assert ghost.recent_prs == [{"old": True}]          # unconsented: never fetched
