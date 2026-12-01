"""Site-wide pages: root redirect, favicon, error pages, skip link."""
import pytest
from django.contrib.auth import get_user_model
from django.template.loader import render_to_string

pytestmark = pytest.mark.django_db


def test_root_goes_to_the_dashboard(client):
    assert client.get("/").url == "/dashboard/"


def test_favicon(client):
    assert client.get("/favicon.ico").url.endswith("web/favicon.svg")


def test_branded_404(client):
    client.force_login(get_user_model().objects.create_user(username="someone"))
    response = client.get("/no-such-page/")
    assert response.status_code == 404 and "Nothing logged here." in response.content.decode()


def test_500_page_renders_without_any_context():
    """The 500 handler renders with no request or user: the template must cope."""
    html = render_to_string("500.html")
    assert "Something broke on our side." in html


def test_every_page_has_a_skip_link(client):
    html = client.get("/dashboard/privacy/").content.decode()
    assert 'href="#main"' in html and 'id="main"' in html


def test_repo_form_errors_are_tied_to_their_input(client):
    from tracker.models import Student
    from django.utils import timezone
    user = get_user_model().objects.create_user(username="asha")
    Student.objects.create(user=user, github_username="asha", consented_at=timezone.now())
    client.force_login(user)
    html = client.post("/dashboard/settings/repos/", {"full_name": "not a repo"}).content.decode()
    assert 'aria-invalid="true"' in html and 'id="id_full_name_error"' in html
    assert 'id="id_full_name_helptext"' in html


def test_delete_page_says_exactly_what_goes(client):
    from datetime import timedelta

    from django.utils import timezone

    from tracker.models import ActivityInterval, Student, TrackedRepo
    user = get_user_model().objects.create_user(username="asha")
    student = Student.objects.create(user=user, github_username="asha", consented_at=timezone.now())
    repo = TrackedRepo.objects.create(student=student, full_name="o/r", hackatime_project="r")
    now = timezone.now()
    for n in range(3):
        ActivityInterval.objects.create(student=student, repo=repo, source="chatgpt", kind="human",
                                        start=now - timedelta(hours=n + 1), end=now - timedelta(hours=n),
                                        ref=str(n) * 64)
    client.force_login(user)
    html = client.get("/dashboard/settings/delete/").content.decode()
    assert "<b>3</b> time intervals" in html and "<b>1</b> registered repo " in html
    assert 'data-expected="asha"' in html
