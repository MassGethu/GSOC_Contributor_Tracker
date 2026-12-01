"""M2: privacy & consent page, ingest token page, "Delete my data"."""
from datetime import UTC, datetime, timedelta

import pytest
from django.contrib.auth import get_user_model
from rest_framework.authtoken.models import Token

from tracker.models import ActivityInterval, Student, TrackedRepo

pytestmark = pytest.mark.django_db
PRIVACY, TOKEN = "/dashboard/privacy/", "/dashboard/settings/token/"
REGENERATE, DELETE = "/dashboard/settings/token/regenerate/", "/dashboard/settings/delete/"


def make_student(username="asha", consented=False):
    user = get_user_model().objects.create_user(username=username)
    return Student.objects.create(
        user=user, github_username=username,
        consented_at=datetime(2026, 12, 1, tzinfo=UTC) if consented else None)


@pytest.fixture
def student():
    return make_student()


@pytest.fixture
def logged_in(client, student):
    client.force_login(student.user)
    return client


# --- Privacy page ------------------------------------------------------------------------

def test_privacy_page_is_public_and_lists_what_is_never_sent(client):
    response = client.get(PRIVACY)
    assert response.status_code == 200
    html = response.content.decode()
    for phrase in ["Message text, prompts, AI responses, file contents, file paths",
                   "Delete my data", "--dry-run",
                   "Self-reported engagement signals, not verified productive hours."]:
        assert phrase in html
    assert 'name="understand"' not in html   # no consent form for anonymous visitors


def test_consent_form_shown_to_student_who_has_not_consented(logged_in):
    assert 'name="understand"' in logged_in.get(PRIVACY).content.decode()


def test_consenting_sets_timestamp_and_goes_to_next_step(logged_in, student):
    response = logged_in.post(PRIVACY, {"understand": "yes"})
    assert response.status_code == 302 and response.url == "/dashboard/start/"
    student.refresh_from_db()
    assert student.consented_at is not None


def test_consent_needs_the_box_ticked(logged_in, student):
    logged_in.post(PRIVACY, {})
    student.refresh_from_db()
    assert student.consented_at is None


def test_consenting_twice_keeps_the_first_date(client):
    student = make_student("bilal", consented=True)
    client.force_login(student.user)
    client.post(PRIVACY, {"understand": "yes"})
    student.refresh_from_db()
    assert student.consented_at == datetime(2026, 12, 1, tzinfo=UTC)


def test_anonymous_consent_post_does_nothing(client):
    assert client.post(PRIVACY, {"understand": "yes"}).url == PRIVACY


# --- Token page: unreachable without consent (M2's "done when") -------------------------

def test_token_page_requires_login(client):
    response = client.get(TOKEN)
    assert response.status_code == 302 and response.url.startswith("/dashboard/sign-in/")


def test_token_page_unreachable_without_consent(logged_in):
    response = logged_in.get(TOKEN)
    assert response.status_code == 302 and response.url == PRIVACY
    assert not Token.objects.exists()   # no token is even created


def test_token_page_shows_token_after_consent(logged_in):
    logged_in.post(PRIVACY, {"understand": "yes"})
    response = logged_in.get(TOKEN)
    assert response.status_code == 200
    assert Token.objects.get().key in response.content.decode()


def test_token_page_without_student_profile_is_403(client):
    client.force_login(get_user_model().objects.create_user(username="staff"))
    assert client.get(TOKEN).status_code == 403


def test_regenerate_replaces_the_token(logged_in):
    logged_in.post(PRIVACY, {"understand": "yes"})
    logged_in.get(TOKEN)
    old = Token.objects.get().key
    logged_in.post(REGENERATE)
    assert Token.objects.count() == 1
    assert Token.objects.get().key != old


def test_regenerate_needs_post_and_consent(logged_in):
    assert logged_in.get(REGENERATE).status_code == 405
    logged_in.post(REGENERATE)
    assert not Token.objects.exists()


def test_old_token_stops_working_after_regenerate(client):
    student = make_student("bilal", consented=True)
    client.force_login(student.user)
    client.get(TOKEN)
    old = Token.objects.get().key
    client.post(REGENERATE)
    # DRF TokenAuthentication looks the key up in this table, so a deleted key is a 401.
    assert not Token.objects.filter(key=old).exists()


# --- Delete my data ----------------------------------------------------------------------

def seed_everything(student):
    student.hackatime_access_token = "hk_secret"
    student.save()
    repo = TrackedRepo.objects.create(student=student, full_name="org/repo", hackatime_project="repo")
    start = datetime(2026, 12, 1, 10, tzinfo=UTC)
    ActivityInterval.objects.create(student=student, repo=repo, source="codex", kind="human",
                                    start=start, end=start + timedelta(minutes=5), ref="a" * 64)
    Token.objects.create(user=student.user)


def test_delete_removes_everything(logged_in, student):
    seed_everything(student)
    other = make_student("bilal")
    seed_everything(other)
    response = logged_in.post(DELETE, {"confirm": "asha"})
    assert response.status_code == 302 and response.url == PRIVACY
    assert not get_user_model().objects.filter(username="asha").exists()
    assert list(Student.objects.values_list("github_username", flat=True)) == ["bilal"]
    assert TrackedRepo.objects.count() == 1         # only bilal's
    assert ActivityInterval.objects.count() == 1    # only bilal's
    assert Token.objects.count() == 1               # only bilal's


def test_delete_logs_you_out(logged_in, student):
    logged_in.post(DELETE, {"confirm": "asha"})
    assert logged_in.get(TOKEN).status_code == 302   # back to the login page


def test_delete_needs_exact_confirmation(logged_in, student):
    seed_everything(student)
    logged_in.post(DELETE, {"confirm": "ASHA"})
    logged_in.post(DELETE, {})
    assert Student.objects.filter(pk=student.pk).exists()
    assert ActivityInterval.objects.count() == 1


def test_delete_page_requires_login(client):
    assert client.get(DELETE).status_code == 302
    assert client.post(DELETE, {"confirm": "asha"}).status_code == 302


def test_delete_get_only_shows_confirmation(logged_in, student):
    response = logged_in.get(DELETE)
    assert response.status_code == 200
    assert Student.objects.filter(pk=student.pk).exists()


def test_pages_use_csrf_protection(student):
    from django.test import Client
    strict = Client(enforce_csrf_checks=True)
    strict.force_login(student.user)
    assert strict.post(PRIVACY, {"understand": "yes"}).status_code == 403
    assert strict.post(DELETE, {"confirm": "asha"}).status_code == 403
