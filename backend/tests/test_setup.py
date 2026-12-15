"""Setup check on the token page, and the onboarding stepper."""
from datetime import UTC, datetime, timedelta

import pytest
from django.contrib.auth import get_user_model

from tracker.models import ActivityInterval, Student, TrackedRepo
from web import setup

pytestmark = pytest.mark.django_db
NOW = datetime(2026, 12, 2, 12, tzinfo=UTC)


def make_student(consented=True, repo=True, hackatime=False):
    user = get_user_model().objects.create_user(username="asha")
    student = Student.objects.create(user=user, github_username="asha",
                                     consented_at=NOW if consented else None,
                                     hackatime_access_token="tok" if hackatime else None)
    if repo:
        TrackedRepo.objects.create(student=student, full_name="org/repo", hackatime_project="p")
    return student


def upload(student, source, received):
    row = ActivityInterval.objects.create(
        student=student, repo=student.repos.get(), source=source, kind="human",
        start=received - timedelta(hours=1), end=received, ref=(source * 64)[:64])
    ActivityInterval.objects.filter(pk=row.pk).update(received_at=received)


def states(student):
    return {c.key: c.state for c in setup.check(student, NOW)}


def test_nothing_yet():
    assert states(make_student()) == {"extension": "waiting", "companion": "waiting",
                                      "hackatime": "off"}


def test_working_quiet_and_per_client_grouping():
    student = make_student(hackatime=True)
    upload(student, "chatgpt", NOW - timedelta(hours=3))          # extension: fresh
    upload(student, "codex", NOW - timedelta(days=5))             # companion: stale
    clients = {c.key: c for c in setup.check(student, NOW)}
    assert {k: c.state for k, c in clients.items()} == {
        "extension": "working", "companion": "quiet", "hackatime": "waiting"}
    assert clients["extension"].last == NOW - timedelta(hours=3)
    assert clients["extension"].intervals == 1


def test_a_hackatime_sync_that_found_nothing_still_counts_as_working():
    student = make_student(hackatime=True)
    student.hackatime_last_synced = NOW - timedelta(minutes=40)
    student.save()
    assert states(student)["hackatime"] == "working"


@pytest.mark.parametrize("consented, repo, data, current", [
    (False, False, False, "privacy"),
    (True, False, False, "repos"),
    (True, True, False, "token"),
    (True, True, True, None),                                     # set up: no stepper
])
def test_onboarding_steps(consented, repo, data, current):
    student = make_student(consented=consented, repo=repo)
    if data:
        upload(student, "chatgpt", NOW)
    flow = setup.onboarding(student)
    assert (flow and flow["current"]) == current
    if flow:
        assert [s["done"] for s in flow["steps"]][0] is True       # signed in already


def test_token_page_shows_tools_and_stepper(client):
    student = make_student()
    client.force_login(student.user)
    html = client.get("/dashboard/settings/token/").content.decode()
    assert "Connect your tools" in html and "Waiting" in html
    assert 'aria-label="Setup progress"' in html and 'class="subnav"' not in html


def test_set_up_member_sees_settings_nav_not_stepper(client):
    student = make_student()
    upload(student, "chatgpt", datetime.now(UTC))
    client.force_login(student.user)
    html = client.get("/dashboard/settings/token/").content.decode()
    assert 'class="subnav"' in html and "Setup progress" not in html
    assert "Working" in html


def test_token_page_gives_a_companion_login_that_works(client):
    # `gsoc-tracker login <token>` alone fails: the companion needs --server first time.
    student = make_student()
    client.force_login(student.user)
    html = client.get("/dashboard/settings/token/").content.decode()
    assert "gsoc-tracker login --server http://testserver" in html


def test_repos_page_leads_on_to_connect_once_a_repo_is_registered(client):
    # A member who went back to Settings (the repos page) mid-setup had no way forward:
    # the Connect step wasn't a link, there was no button, and the Hackatime tab is hidden.
    student = make_student()
    client.force_login(student.user)
    html = client.get("/dashboard/settings/repos/").content.decode()
    assert html.count('href="/dashboard/settings/token/"') == 2   # Connect step + Continue
    assert "Continue" in html


def test_repos_page_has_no_continue_before_a_repo_is_registered(client):
    student = make_student(repo=False)
    client.force_login(student.user)
    html = client.get("/dashboard/settings/repos/").content.decode()
    assert 'href="/dashboard/settings/token/"' not in html


def test_set_up_member_sees_no_continue_on_repos_page(client):
    student = make_student()
    upload(student, "chatgpt", datetime.now(UTC))
    client.force_login(student.user)
    html = client.get("/dashboard/settings/repos/").content.decode()
    assert "Continue" not in html and 'class="subnav"' in html


def test_companion_row_names_antigravity():
    companion = next(c for c in setup.check(make_student(), NOW) if c.key == "companion")
    assert "Antigravity" in companion.what
