"""B2: GET /api/v1/me/repos/ and POST /api/v1/ingest/ — one test per rule in
docs/API.md §3, plus the idempotency cases."""
import hashlib
from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from tracker.models import ActivityInterval, Student, TrackedRepo

pytestmark = pytest.mark.django_db
INGEST = "/api/v1/ingest/"
REPOS = "/api/v1/me/repos/"
REF = hashlib.sha256(b"codex:session-123").hexdigest()


def iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def ago(minutes):
    return (timezone.now() - timedelta(minutes=minutes)).replace(microsecond=0)


def make_student(username="asha", consented=True, repo="learningequality/kolibri"):
    user = get_user_model().objects.create_user(username=username)
    student = Student.objects.create(user=user, github_username=username,
                                     consented_at=timezone.now() if consented else None)
    if repo:
        TrackedRepo.objects.create(student=student, full_name=repo, hackatime_project="kolibri")
    return student


def client_for(student):
    client = APIClient()
    token = Token.objects.create(user=student.user)
    client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")
    return client


def interval(start=None, minutes=15, **overrides):
    start = start or ago(60)
    item = {"start": iso(start), "end": iso(start + timedelta(minutes=minutes)),
            "kind": "human", "ref": REF}
    item.update(overrides)
    return item


def payload(intervals=None, **overrides):
    body = {"client": {"name": "companion", "version": "0.1.0"}, "source": "codex",
            "repo": "learningequality/kolibri",
            "intervals": intervals if intervals is not None else [interval()]}
    body.update(overrides)
    return body


@pytest.fixture
def student():
    return make_student()


@pytest.fixture
def api(student):
    return client_for(student)


def post(api, body):
    return api.post(INGEST, body, format="json")


def assert_400(response, key):
    assert response.status_code == 400, response.content
    assert key in response.json()["errors"], response.json()


# --- GET /me/repos/ -----------------------------------------------------------------

def test_me_repos_returns_contract_shape(api):
    response = api.get(REPOS)
    assert response.status_code == 200
    assert response.json() == {
        "github_username": "asha",
        "repos": [{"full_name": "learningequality/kolibri", "hackatime_project": "kolibri"}],
    }


def test_me_repos_requires_token():
    assert APIClient().get(REPOS).status_code == 401


# --- Auth and consent ------------------------------------------------------------------

def test_ingest_requires_token():
    assert APIClient().post(INGEST, payload(), format="json").status_code == 401


def test_bad_token_is_401():
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION="Token not-a-real-token")
    assert client.post(INGEST, payload(), format="json").status_code == 401


def test_no_student_profile_is_403():
    user = get_user_model().objects.create_user(username="staff")
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Token {Token.objects.create(user=user).key}")
    assert client.post(INGEST, payload(), format="json").status_code == 403


def test_no_consent_is_403_and_stores_nothing():
    api = client_for(make_student("bilal", consented=False))
    assert post(api, payload()).status_code == 403
    assert api.get(REPOS).status_code == 403
    assert not ActivityInterval.objects.exists()


# --- Happy path ------------------------------------------------------------------------

def test_valid_payload_is_stored(api, student):
    start = ago(60)
    response = post(api, payload([interval(start=start, minutes=17)]))
    assert response.status_code == 201
    assert response.json() == {"accepted": 1, "updated": 0, "duplicates": 0}
    row = ActivityInterval.objects.get()
    assert (row.student, row.source, row.kind, row.ref) == (student, "codex", "human", REF)
    assert row.start == start and row.end == start + timedelta(minutes=17)


def test_extension_client_and_chat_source(api):
    body = payload(client={"name": "extension", "version": "1.0.0"}, source="chatgpt")
    assert post(api, body).status_code == 201


def test_repo_match_is_case_insensitive(api):
    assert post(api, payload(repo="LearningEquality/Kolibri")).status_code == 201


def test_agent_kind_is_accepted(api):
    assert post(api, payload([interval(kind="agent")])).status_code == 201


def test_get_is_not_allowed(api):
    assert api.get(INGEST).status_code == 405


# --- Strict schema: unknown or missing keys anywhere → 400 -----------------------------

def test_unknown_top_level_key(api):
    assert_400(post(api, payload(chat_title="GSoC proposal")), "chat_title")


def test_unknown_client_key(api):
    assert_400(post(api, payload(client={"name": "companion", "version": "0.1.0",
                                         "os": "mac"})), "client.os")


def test_unknown_interval_key_is_rejected_and_nothing_stored(api):
    # The privacy rule in action: a client that tries to send content fails loudly.
    response = post(api, payload([interval(), interval(start=ago(30), prompt="fix the bug")]))
    assert_400(response, "intervals[1].prompt")
    assert not ActivityInterval.objects.exists()


@pytest.mark.parametrize("missing", ["client", "source", "repo", "intervals"])
def test_missing_top_level_key(api, missing):
    body = payload()
    del body[missing]
    assert_400(post(api, body), missing)


def test_missing_interval_key(api):
    item = interval()
    del item["ref"]
    assert_400(post(api, payload([item])), "intervals[0].ref")


def test_body_must_be_an_object(api):
    assert_400(post(api, [payload()]), "non_field_errors")


def test_malformed_json(api):
    response = api.post(INGEST, "{not json", content_type="application/json")
    assert_400(response, "non_field_errors")


def test_form_posts_are_rejected(api):
    assert api.post(INGEST, {"source": "codex"}).status_code == 415


# --- Field rules ------------------------------------------------------------------------

@pytest.mark.parametrize("name", ["browser", "", None])
def test_client_name(api, name):
    assert_400(post(api, payload(client={"name": name, "version": "0.1.0"})), "client.name")


@pytest.mark.parametrize("version", ["", "x" * 33, 1])
def test_client_version(api, version):
    assert_400(post(api, payload(client={"name": "companion", "version": version})),
               "client.version")


@pytest.mark.parametrize("source", ["hackatime", "vscode", ""])
def test_source(api, source):
    assert_400(post(api, payload(source=source)), "source")


@pytest.mark.parametrize("repo", ["kolibri", "a/b/c", "/kolibri", 42])
def test_repo_format(api, repo):
    assert_400(post(api, payload(repo=repo)), "repo")


def test_unregistered_repo_is_422(api):
    response = post(api, payload(repo="someone/else"))
    assert response.status_code == 422
    assert response.json() == {"errors": {"repo": ["not registered for this student"]}}


def test_another_students_repo_is_422():
    make_student("bilal", repo="bilal/private-thing")
    api = client_for(make_student("asha"))
    assert post(api, payload(repo="bilal/private-thing")).status_code == 422


def test_intervals_must_not_be_empty(api):
    assert_400(post(api, payload([])), "intervals")


def test_at_most_500_intervals(api):
    many = [interval(start=ago(600) + timedelta(minutes=i), minutes=1) for i in range(501)]
    assert_400(post(api, payload(many)), "intervals")


def test_exactly_500_intervals_is_fine(api):
    many = [interval(start=ago(600) + timedelta(minutes=i), minutes=1) for i in range(500)]
    response = post(api, payload(many))
    assert response.status_code == 201
    assert response.json()["accepted"] == 500


@pytest.mark.parametrize("value", ["2026-12-02T09:14:05", "2026-12-02T09:14:05+05:30",
                                   "yesterday", 1733130845])
def test_timestamps_must_be_utc_with_z(api, value):
    assert_400(post(api, payload([{**interval(), "start": value}])), "intervals[0].start")


def test_end_must_be_after_start(api):
    response = post(api, payload([interval(), interval(start=ago(30), minutes=0)]))
    assert response.json()["errors"]["intervals[1].end"] == ["must be after start"]


def test_max_60_minutes(api):
    assert_400(post(api, payload([interval(start=ago(200), minutes=61)])), "intervals[0].end")


def test_exactly_60_minutes_is_fine(api):
    assert post(api, payload([interval(start=ago(200), minutes=60)])).status_code == 201


def test_not_more_than_5_minutes_in_future(api):
    assert_400(post(api, payload([interval(start=ago(0), minutes=10)])), "intervals[0].end")


def test_slightly_in_future_is_fine(api):
    # Clock skew: an end up to 5 minutes ahead is allowed.
    assert post(api, payload([interval(start=ago(10), minutes=13)])).status_code == 201


def test_not_older_than_14_days(api):
    old = timezone.now() - timedelta(days=14, minutes=5)
    assert_400(post(api, payload([interval(start=old)])), "intervals[0].start")


@pytest.mark.parametrize("kind", ["robot", "", None])
def test_kind(api, kind):
    assert_400(post(api, payload([interval(kind=kind)])), "intervals[0].kind")


@pytest.mark.parametrize("ref", ["session-123", REF.upper(), REF[:-1], REF + "0", None])
def test_ref_must_be_sha256_hex(api, ref):
    # Raw IDs must never be sent — only sha256("<source>:<id>").
    assert_400(post(api, payload([interval(ref=ref)])), "intervals[0].ref")


# --- Idempotency and growing sessions ------------------------------------------------------

def test_resending_is_a_duplicate(api):
    body = payload([interval(start=ago(60), minutes=10)])
    post(api, body)
    response = post(api, body)
    assert response.json() == {"accepted": 0, "updated": 0, "duplicates": 1}
    assert ActivityInterval.objects.count() == 1


def test_growing_session_extends_end(api):
    start = ago(60)
    post(api, payload([interval(start=start, minutes=20)]))
    response = post(api, payload([interval(start=start, minutes=50)]))
    assert response.json() == {"accepted": 0, "updated": 1, "duplicates": 0}
    assert ActivityInterval.objects.get().end == start + timedelta(minutes=50)


def test_same_chat_used_twice_in_a_day_keeps_both_sessions(api):
    # Same ref (same chat), two sessions hours apart: two rows, neither replaces the other.
    morning, afternoon = ago(5 * 60), ago(2 * 60)
    post(api, payload([interval(start=morning, minutes=32)]))
    response = post(api, payload([interval(start=afternoon, minutes=32)]))
    assert response.json() == {"accepted": 1, "updated": 0, "duplicates": 0}
    rows = ActivityInterval.objects.filter(ref=REF).order_by("start")
    assert [(r.start, r.end - r.start) for r in rows] == [
        (morning, timedelta(minutes=32)), (afternoon, timedelta(minutes=32))]


def test_shorter_resend_never_shrinks(api):
    start = ago(60)
    post(api, payload([interval(start=start, minutes=50)]))
    response = post(api, payload([interval(start=start, minutes=20)]))
    assert response.json()["duplicates"] == 1
    assert ActivityInterval.objects.get().end == start + timedelta(minutes=50)


def test_same_key_twice_in_one_request(api):
    start = ago(60)
    response = post(api, payload([interval(start=start, minutes=10),
                                  interval(start=start, minutes=25)]))
    assert response.json() == {"accepted": 1, "updated": 1, "duplicates": 0}
    assert ActivityInterval.objects.get().end == start + timedelta(minutes=25)


def test_mixed_batch_counts(api):
    a, b = ago(120), ago(60)
    post(api, payload([interval(start=a, minutes=10), interval(start=b, minutes=10)]))
    response = post(api, payload([
        interval(start=a, minutes=10),          # duplicate
        interval(start=b, minutes=30),          # grew
        interval(start=ago(30), minutes=5),     # new
    ]))
    assert response.json() == {"accepted": 1, "updated": 1, "duplicates": 1}


def test_same_start_and_ref_from_another_source_is_separate(api):
    start = ago(60)
    post(api, payload([interval(start=start)], source="codex"))
    response = post(api, payload([interval(start=start)], source="claude_code"))
    assert response.json()["accepted"] == 1
    assert ActivityInterval.objects.count() == 2


def test_students_dont_collide():
    start = ago(60)
    for name in ["asha", "bilal"]:
        response = post(client_for(make_student(name)), payload([interval(start=start)]))
        assert response.json()["accepted"] == 1
    assert ActivityInterval.objects.count() == 2


def test_error_shape_matches_contract(api):
    # API.md §3: 400 { "errors": { "intervals[2].end": ["must be after start"] } }
    items = [interval(start=ago(90)), interval(start=ago(60)), interval(start=ago(30), minutes=0)]
    assert post(api, payload(items)).json() == {
        "errors": {"intervals[2].end": ["must be after start"]}}
