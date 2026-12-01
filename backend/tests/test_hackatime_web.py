"""B4: Connect / callback / disconnect pages. Hackatime itself is faked."""
from datetime import UTC, datetime
from html import unescape
from urllib.parse import parse_qs, urlparse

import pytest
from django.contrib.auth import get_user_model

from tracker import hackatime
from tracker.models import Student, TrackedRepo
from web import views

pytestmark = pytest.mark.django_db
PAGE = "/dashboard/settings/hackatime/"
CONNECT, CALLBACK, DISCONNECT = PAGE + "connect/", PAGE + "callback/", PAGE + "disconnect/"


@pytest.fixture(autouse=True)
def oauth_app(settings):
    settings.HACKATIME_OAUTH_CLIENT_ID = "cid"
    settings.HACKATIME_OAUTH_CLIENT_SECRET = "csecret"


@pytest.fixture
def calls(monkeypatch):
    """Record and fake every call into the Hackatime client."""
    log = {"exchange": [], "revoke": [], "sync": []}

    def exchange(code, redirect_uri, verifier):
        log["exchange"].append((code, redirect_uri, verifier))
        return "fresh-token"

    def sync(student):
        log["sync"].append(student.github_username)
        return type("R", (), {"disconnected": False, "days": 7, "intervals": 3})()

    monkeypatch.setattr(hackatime, "exchange_code", exchange)
    monkeypatch.setattr(hackatime, "revoke", lambda token: log["revoke"].append(token))
    monkeypatch.setattr(views, "sync_student", sync)
    return log


def make_student(client, consented=True, token=None):
    user = get_user_model().objects.create_user(username="asha")
    student = Student.objects.create(
        user=user, github_username="asha", hackatime_access_token=token,
        consented_at=datetime(2026, 12, 1, tzinfo=UTC) if consented else None)
    TrackedRepo.objects.create(student=student, full_name="org/repo", hackatime_project="repo")
    client.force_login(user)
    return student


def start_connect(client):
    response = client.post(CONNECT)
    query = parse_qs(urlparse(response.url).query)
    return response, query


# --- Page -----------------------------------------------------------------------------------

def test_page_needs_consent(client):
    make_student(client, consented=False)
    assert client.get(PAGE).url == "/dashboard/privacy/"


def test_page_offers_connect_and_lists_projects(client):
    make_student(client)
    html = client.get(PAGE).content.decode()
    assert f'action="{CONNECT}"' in html and "org/repo" in html
    assert "Hackatime" in html.split("<nav", 1)[1]           # nav link


def test_page_when_server_not_configured(client, settings):
    settings.HACKATIME_OAUTH_CLIENT_ID = ""
    make_student(client)
    html = client.get(PAGE).content.decode()
    assert f'action="{CONNECT}"' not in html and "isn't set up" in html


def test_page_shows_connected_state_without_the_token(client):
    make_student(client, token="secret-tok")
    html = client.get(PAGE).content.decode()
    assert "Connected" in html and "Disconnect Hackatime" in html
    assert "secret-tok" not in html


# --- Connect ---------------------------------------------------------------------------------

def test_connect_redirects_to_hackatime_with_pkce_and_state(client):
    make_student(client)
    response, query = start_connect(client)
    url = urlparse(response.url)
    assert (url.netloc, url.path) == ("hackatime.hackclub.com", "/oauth/authorize")
    assert query["client_id"] == ["cid"] and query["scope"] == ["read"]
    assert query["response_type"] == ["code"] and query["code_challenge_method"] == ["S256"]
    assert query["redirect_uri"] == ["http://testserver" + CALLBACK]
    pending = client.session["hackatime_oauth"]
    assert query["state"] == [pending["state"]]
    assert query["code_challenge"] == [hackatime.pkce_challenge(pending["verifier"])]
    assert "csecret" not in response.url


def test_connect_needs_post(client):
    make_student(client)
    assert client.get(CONNECT).status_code == 405


def test_connect_needs_consent(client):
    make_student(client, consented=False)
    assert client.post(CONNECT).url == "/dashboard/privacy/"


# --- Callback --------------------------------------------------------------------------------

def test_callback_stores_token_and_syncs(client, calls):
    student = make_student(client)
    _, query = start_connect(client)
    verifier = client.session["hackatime_oauth"]["verifier"]
    response = client.get(CALLBACK, {"code": "abc", "state": query["state"][0]})
    assert response.url == PAGE
    student.refresh_from_db()
    assert student.hackatime_access_token == "fresh-token"
    assert calls["exchange"] == [("abc", "http://testserver" + CALLBACK, verifier)]
    assert calls["sync"] == ["asha"]
    assert "hackatime_oauth" not in client.session            # state is single-use


def test_callback_rejects_wrong_state(client, calls):
    student = make_student(client)
    start_connect(client)
    client.get(CALLBACK, {"code": "abc", "state": "forged"})
    student.refresh_from_db()
    assert student.hackatime_access_token is None and calls["exchange"] == []


def test_callback_without_starting_is_rejected(client, calls):
    make_student(client)
    client.get(CALLBACK, {"code": "abc", "state": "anything"})
    assert calls["exchange"] == []


def test_callback_cannot_be_replayed(client, calls):
    make_student(client)
    _, query = start_connect(client)
    client.get(CALLBACK, {"code": "abc", "state": query["state"][0]})
    client.get(CALLBACK, {"code": "abc", "state": query["state"][0]})
    assert len(calls["exchange"]) == 1


def test_student_denying_access_stores_nothing(client, calls):
    student = make_student(client)
    _, query = start_connect(client)
    client.get(CALLBACK, {"error": "access_denied", "state": query["state"][0]})
    student.refresh_from_db()
    assert student.hackatime_access_token is None and calls["exchange"] == []


def test_failed_exchange_stores_nothing(client, calls, monkeypatch):
    student = make_student(client)
    _, query = start_connect(client)

    def fail(*a):
        raise hackatime.HackatimeError("HTTP 400")
    monkeypatch.setattr(hackatime, "exchange_code", fail)
    response = client.get(CALLBACK, {"code": "abc", "state": query["state"][0]}, follow=True)
    student.refresh_from_db()
    assert student.hackatime_access_token is None
    assert "didn't accept" in unescape(response.content.decode())


def test_sync_outage_still_connects(client, calls, monkeypatch):
    student = make_student(client)
    _, query = start_connect(client)

    def down(student):
        raise hackatime.HackatimeError("HTTP 502")
    monkeypatch.setattr(views, "sync_student", down)
    response = client.get(CALLBACK, {"code": "abc", "state": query["state"][0]}, follow=True)
    student.refresh_from_db()
    assert student.hackatime_access_token == "fresh-token"
    assert "within the hour" in unescape(response.content.decode())


def test_reconnecting_revokes_the_old_token(client, calls):
    make_student(client, token="old-token")
    _, query = start_connect(client)
    client.get(CALLBACK, {"code": "abc", "state": query["state"][0]})
    assert calls["revoke"] == ["old-token"]


# --- Disconnect and delete --------------------------------------------------------------------

def test_disconnect_revokes_and_clears(client, calls):
    student = make_student(client, token="tok")
    assert client.post(DISCONNECT).url == PAGE
    student.refresh_from_db()
    assert student.hackatime_access_token is None
    assert calls["revoke"] == ["tok"]


def test_disconnect_needs_post(client, calls):
    student = make_student(client, token="tok")
    assert client.get(DISCONNECT).status_code == 405
    student.refresh_from_db()
    assert student.hackatime_access_token == "tok"


def test_delete_my_data_revokes_hackatime(client, calls):
    make_student(client, token="tok")
    client.post("/dashboard/settings/delete/", {"confirm": "asha"})
    assert calls["revoke"] == ["tok"]
    assert not Student.objects.exists()
