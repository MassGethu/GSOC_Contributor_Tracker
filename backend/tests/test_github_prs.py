"""B5/B6: recent PRs from GitHub search, and the hourly command that stores them."""
from datetime import UTC, datetime

import pytest
import requests
from django.contrib.auth import get_user_model
from django.core.management import CommandError, call_command

from tracker import github_prs
from tracker.models import PullRequest, Student, TrackedRepo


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
        (3, "merged", datetime(2026, 12, 2, 9, tzinfo=UTC)), (2, "open", None), (1, "closed", None)]
    assert prs[0]["created_at"] == datetime(2026, 12, 1, 10, tzinfo=UTC)
    assert seen[0]["params"]["q"] == "repo:o/r author:asha type:pr"
    assert seen[0]["params"]["per_page"] == 100


def test_drops_anything_not_a_github_pr_link(monkeypatch):
    serve(monkeypatch, FakeResponse(body={"items": [
        item(1, url="javascript:alert(1)"), item(2, url="https://evil.example/pull/2"),
        {**item(3), "number": "3"}, {**item(5), "created_at": "yesterday"}, item(4)]}))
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
def test_command_upserts_keeps_prs_on_failure_and_exits_non_zero(monkeypatch):
    def make(name, consented=True):
        user = get_user_model().objects.create_user(username=name)
        student = Student.objects.create(user=user, github_username=name,
                                         consented_at=datetime(2026, 12, 1, tzinfo=UTC)
                                         if consented else None)
        repo = TrackedRepo.objects.create(student=student, full_name=f"o/{name}",
                                          hackatime_project="p")
        PullRequest.objects.create(repo=repo, number=1, title="old", state="open",
                                   url=f"https://github.com/o/{name}/pull/1",
                                   created_at=datetime(2026, 11, 1, tzinfo=UTC))
        return repo
    good, bad, ghost = make("good"), make("bad"), make("ghost", consented=False)
    merged = datetime(2026, 12, 1, 12, tzinfo=UTC)

    def fake(full_name, user):
        if user == "bad":
            raise github_prs.GitHubError("rate limited")
        return [
            {"number": 2, "title": "new", "url": f"https://github.com/{full_name}/pull/2",
             "state": "open", "created_at": merged, "merged_at": None},
            {"number": 1, "title": "old, renamed", "url": f"https://github.com/{full_name}/pull/1",
             "state": "merged", "created_at": datetime(2026, 11, 1, tzinfo=UTC), "merged_at": merged},
        ]
    monkeypatch.setattr("tracker.management.commands.sync_github_prs.recent_prs", fake)

    with pytest.raises(CommandError):
        call_command("sync_github_prs")
    for repo in (good, bad, ghost):
        repo.refresh_from_db()
    assert [(p.number, p.title, p.state, p.merged_at) for p in good.pull_requests.order_by("number")] == [
        (1, "old, renamed", "merged", merged), (2, "new", "open", None)]
    assert good.prs_checked_at is not None
    assert [p.title for p in bad.pull_requests.all()] == ["old"] and bad.prs_checked_at is None
    assert [p.title for p in ghost.pull_requests.all()] == ["old"]       # unconsented: never fetched

    with pytest.raises(CommandError):
        call_command("sync_github_prs")                                   # run again
    assert good.pull_requests.count() == 2                                # never duplicates


@pytest.mark.django_db(transaction=True)
def test_migration_moves_b5_json_prs_into_rows():
    from django.db import connection
    from django.db.migrations.executor import MigrationExecutor

    executor = MigrationExecutor(connection)
    executor.migrate([("tracker", "0002_repo_recent_prs")])
    old = executor.loader.project_state([("tracker", "0002_repo_recent_prs")]).apps
    user = old.get_model("auth", "User").objects.create(username="asha")
    student = old.get_model("tracker", "Student").objects.create(user=user, github_username="asha")
    old.get_model("tracker", "TrackedRepo").objects.create(
        student=student, full_name="o/r", hackatime_project="p", recent_prs=[
            {"number": 7, "title": "Fix", "url": "https://github.com/o/r/pull/7", "state": "merged",
             "created_at": "2026-11-30T08:00:00Z", "merged_at": "2026-12-01T08:00:00Z"},
            {"number": 8, "title": "no date", "url": "https://github.com/o/r/pull/8", "state": "open"},
            {"number": 9, "title": "bad url", "url": "javascript:x", "state": "open",
             "created_at": "2026-11-30T08:00:00Z"},
            "not a dict",
        ])

    executor = MigrationExecutor(connection)
    executor.loader.build_graph()
    executor.migrate(executor.loader.graph.leaf_nodes())
    pr = PullRequest.objects.get()
    assert (pr.number, pr.state, pr.merged_at) == (7, "merged", datetime(2026, 12, 1, 8, tzinfo=UTC))
