"""B3: GitHub sign-in, onboarding routing and repo registration."""
from datetime import UTC, datetime, timedelta

import pytest
from allauth.socialaccount.models import SocialAccount, SocialLogin
from django.contrib.auth import get_user_model
from django.contrib.sessions.middleware import SessionMiddleware
from django.test import RequestFactory

from tracker.models import ActivityInterval, Student, TrackedRepo
from web.adapters import GitHubStudentAdapter, NoPasswordSignupAdapter, ensure_student

pytestmark = pytest.mark.django_db
START, REPOS, SIGN_IN = "/dashboard/start/", "/dashboard/settings/repos/", "/dashboard/sign-in/"


def make_student(username="asha", consented=True, repo=None):
    user = get_user_model().objects.create_user(username=username)
    student = Student.objects.create(
        user=user, github_username=username,
        consented_at=datetime(2026, 12, 1, tzinfo=UTC) if consented else None)
    if repo:
        TrackedRepo.objects.create(student=student, full_name=repo, hackatime_project="x")
    return student


def login(client, student):
    client.force_login(student.user)
    return client


# --- Sign-in page -------------------------------------------------------------------------

def test_sign_in_page_posts_to_github(client):
    html = client.get(SIGN_IN).content.decode()
    assert 'action="/accounts/github/login/' in html
    assert 'method="post"' in html            # login starts with a CSRF-protected POST
    assert "no access to your repos" in html


def test_signed_in_user_skips_sign_in_page(client):
    login(client, make_student())
    assert client.get(SIGN_IN).url == START


def test_privacy_page_offers_sign_in_to_visitors(client):
    assert SIGN_IN in client.get("/dashboard/privacy/").content.decode()


def test_github_requests_no_scopes(settings):
    assert settings.SOCIALACCOUNT_PROVIDERS["github"]["SCOPE"] == []
    assert settings.SOCIALACCOUNT_STORE_TOKENS is False


def test_password_signup_is_closed(client):
    client.post("/accounts/signup/", {"username": "mallory", "password1": "x" * 12,
                                      "password2": "x" * 12})
    assert not get_user_model().objects.filter(username="mallory").exists()
    assert NoPasswordSignupAdapter().is_open_for_signup(None) is False


# --- Creating the student from GitHub ---------------------------------------------------------

def github_login(login_name, uid="1001", user=None):
    user = user or get_user_model()(username=login_name)
    account = SocialAccount(provider="github", uid=uid, extra_data={"login": login_name})
    return SocialLogin(user=user, account=account)


def request_with_session():
    request = RequestFactory().get("/accounts/github/login/callback/")
    SessionMiddleware(lambda r: None).process_request(request)
    return request


def test_first_github_sign_in_creates_student():
    user = GitHubStudentAdapter().save_user(request_with_session(), github_login("asha"))
    student = Student.objects.get(user=user)
    assert student.github_username == "asha"
    assert student.consented_at is None       # consent still has to be given


def test_github_rename_is_picked_up():
    student = make_student("old-name")
    ensure_student(student.user, "new-name")
    student.refresh_from_db()
    assert student.github_username == "new-name"


def test_only_github_can_sign_up():
    adapter = GitHubStudentAdapter()
    assert adapter.is_open_for_signup(None, github_login("asha"))
    other = SocialLogin(user=get_user_model()(username="x"),
                        account=SocialAccount(provider="google", uid="1", extra_data={}))
    assert not adapter.is_open_for_signup(None, other)


# --- Onboarding routing --------------------------------------------------------------------------

def test_start_requires_sign_in(client):
    assert client.get(START).url.startswith(SIGN_IN)


def test_start_sends_new_student_to_consent(client):
    login(client, make_student(consented=False))
    assert client.get(START).url == "/dashboard/privacy/"


def test_start_sends_consented_student_without_repo_to_repos(client):
    login(client, make_student())
    assert client.get(START).url == REPOS


def test_start_sends_onboarded_student_to_token(client):
    login(client, make_student(repo="org/repo"))
    assert client.get(START).url == "/dashboard/settings/token/"


def test_start_sends_student_with_uploads_home(client):
    student = make_student(repo="org/repo")
    ActivityInterval.objects.create(
        student=student, repo=student.repos.get(), source="chatgpt", kind="human",
        start=datetime(2026, 12, 1, 9, tzinfo=UTC), end=datetime(2026, 12, 1, 10, tzinfo=UTC),
        ref="r" * 64)
    login(client, student)
    assert client.get(START).url == f"/dashboard/students/{student.github_username}/"   # their own page


def test_start_sends_staff_without_profile_to_the_mentor_area(client):
    client.force_login(get_user_model().objects.create_user(username="mentor", is_staff=True))
    assert client.get(START).url == "/dashboard/mentor/"


def test_start_without_student_profile_is_403(client):
    client.force_login(get_user_model().objects.create_user(username="staff"))
    assert client.get(START).status_code == 403


# --- Repo registration ------------------------------------------------------------------------------

def test_repos_page_requires_consent(client):
    login(client, make_student(consented=False))
    assert client.get(REPOS).url == "/dashboard/privacy/"


def test_register_first_repo_then_continue(client):
    student = make_student()
    login(client, student)
    response = client.post(REPOS, {"full_name": "learningequality/kolibri", "hackatime_project": ""})
    assert response.url == START
    repo = student.repos.get()
    assert (repo.full_name, repo.hackatime_project) == ("learningequality/kolibri", "kolibri")


@pytest.mark.parametrize("pasted", [
    "https://github.com/learningequality/kolibri",
    "github.com/learningequality/kolibri.git",
    "  learningequality/kolibri/  ",
])
def test_pasted_github_urls_are_normalised(client, pasted):
    student = make_student()
    login(client, student)
    client.post(REPOS, {"full_name": pasted, "hackatime_project": "kolibri"})
    assert student.repos.get().full_name == "learningequality/kolibri"


@pytest.mark.parametrize("bad", ["kolibri", "a/b/c", "-bad/repo", "owner/", "own er/repo"])
def test_invalid_repo_names_are_rejected(client, bad):
    student = make_student()
    login(client, student)
    response = client.post(REPOS, {"full_name": bad, "hackatime_project": ""})
    assert response.status_code == 200
    assert "Use the form owner/name" in response.content.decode()
    assert not student.repos.exists()


def test_duplicate_repo_is_rejected_case_insensitively(client):
    student = make_student(repo="learningequality/kolibri")
    login(client, student)
    response = client.post(REPOS, {"full_name": "LearningEquality/Kolibri", "hackatime_project": ""})
    assert "already registered" in response.content.decode()
    assert student.repos.count() == 1


def test_remove_repo_also_removes_its_intervals(client):
    student = make_student(repo="org/repo")
    repo = student.repos.get()
    start = datetime(2026, 12, 1, 10, tzinfo=UTC)
    ActivityInterval.objects.create(student=student, repo=repo, source="codex", kind="human",
                                    start=start, end=start + timedelta(minutes=5), ref="a" * 64)
    login(client, student)
    client.post(f"/dashboard/settings/repos/{repo.id}/remove/")
    assert not TrackedRepo.objects.exists()
    assert not ActivityInterval.objects.exists()


def test_cannot_remove_another_students_repo(client):
    other = make_student("bilal", repo="bilal/thing")
    login(client, make_student("asha"))
    client.post(f"/dashboard/settings/repos/{other.repos.get().id}/remove/")
    assert other.repos.exists()


def test_remove_needs_post(client):
    student = make_student(repo="org/repo")
    login(client, student)
    assert client.get(f"/dashboard/settings/repos/{student.repos.get().id}/remove/").status_code == 405


def test_continue_with_github_redirects_to_github_without_scopes(client, settings):
    from urllib.parse import parse_qs, urlparse
    settings.SOCIALACCOUNT_PROVIDERS = {
        "github": {"SCOPE": [], "APPS": [{"client_id": "test-client-id", "secret": "x"}]}}
    response = client.post("/accounts/github/login/")
    assert response.status_code == 302
    url = urlparse(response.url)
    assert (url.netloc, url.path) == ("github.com", "/login/oauth/authorize")
    query = parse_qs(url.query)
    assert query["client_id"] == ["test-client-id"]
    assert query.get("scope", [""]) == [""]          # public profile only
    assert query["redirect_uri"][0].endswith("/accounts/github/login/callback/")
