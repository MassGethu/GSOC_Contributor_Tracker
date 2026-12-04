"""Request mentor help: a student asks about a hitch from their member page; it tops the
mentor queue until handled. Only the student and mentors see it (mentor side: test_mentor.py)."""
from datetime import UTC, datetime

import pytest
from django.contrib.auth import get_user_model

from tracker.models import HelpRequest, Student
from web import mentor

pytestmark = pytest.mark.django_db
NOW = datetime(2026, 12, 2, 12, tzinfo=UTC)
ASK = "/dashboard/help/"


@pytest.fixture(autouse=True)
def frozen(monkeypatch):
    for module in ("web.note_views", "web.views", "web.mentor_views"):
        monkeypatch.setattr(f"{module}.timezone.now", lambda: NOW)


def make(name, consented=True):
    user = get_user_model().objects.create_user(username=name)
    return Student.objects.create(user=user, github_username=name,
                                  consented_at=NOW if consented else None)


def test_asking_puts_it_at_the_top_of_the_mentor_queue(client):
    bilal = make("bilal")
    client.force_login(bilal.user)
    r = client.post(ASK, {"message": "  pytest can't find the fixtures\r\n\r\n\r\nI tried -p  "})
    assert r.status_code == 302 and r["Location"].endswith("/students/bilal/#help")
    req = HelpRequest.objects.get()
    assert (req.student, req.message, req.is_open) == (bilal, "pytest can't find the fixtures\n\nI tried -p", True)
    entry = mentor.cohort(NOW)[0]
    assert entry.help == req and entry.reasons[0].kind == "help"


def test_one_open_request_at_a_time_and_limits(client):
    bilal = make("bilal")
    client.force_login(bilal.user)
    client.post(ASK, {"message": " "})
    client.post(ASK, {"message": "x" * (HelpRequest.LIMIT + 1)})
    assert not HelpRequest.objects.exists()
    client.post(ASK, {"message": "First"})
    response = client.post(ASK, {"message": "Second"}, follow=True)
    assert "already have a request open" in response.content.decode()
    assert HelpRequest.objects.count() == 1
    HelpRequest.objects.update(handled_at=NOW)
    client.post(ASK, {"message": "Second"})
    assert HelpRequest.objects.count() == 2


def test_withdraw_only_your_own_open_request(client):
    bilal, asha = make("bilal"), make("asha")
    theirs = HelpRequest.objects.create(student=asha, message="asha's")
    mine = HelpRequest.objects.create(student=bilal, message="mine")
    client.force_login(bilal.user)
    assert client.post(f"{ASK}{theirs.pk}/withdraw/").status_code == 404
    client.post(f"{ASK}{mine.pk}/withdraw/")
    assert list(HelpRequest.objects.values_list("message", flat=True)) == ["asha's"]
    done = HelpRequest.objects.create(student=bilal, message="done", handled_at=NOW)
    assert client.post(f"{ASK}{done.pk}/withdraw/").status_code == 404


def test_needs_sign_in_consent_and_post(client):
    assert client.post(ASK, {"message": "x"}).status_code == 302          # to sign-in
    client.force_login(make("pending", consented=False).user)
    assert client.post(ASK, {"message": "x"}).status_code == 404
    assert client.get(ASK).status_code == 405


def test_member_page_shows_it_to_the_student_and_mentors_only(client):
    bilal, asha = make("bilal"), make("asha")
    teacher = get_user_model().objects.create_user(username="teacher", is_staff=True)
    HelpRequest.objects.create(student=bilal, message="Stuck on <b>CI</b>", reply="Rerun it",
                               replied_at=NOW, replied_by=teacher)
    page = "/dashboard/students/bilal/"
    client.force_login(bilal.user)
    mine = client.get(page).content.decode()
    assert "Stuck on &lt;b&gt;CI&lt;/b&gt;" in mine and "Rerun it" in mine and "Reply from teacher" in mine
    assert "Waiting for a mentor" in mine and "Take it back" in mine
    assert 'action="/dashboard/help/"' not in mine                       # one open at a time
    client.force_login(asha.user)
    theirs = client.get(page).content.decode()
    assert "Stuck on" not in theirs and "Mentor help" not in theirs
    client.force_login(teacher)
    mentors = client.get(page).content.decode()
    assert "Stuck on" in mentors and "Answer in their file" in mentors and "Take it back" not in mentors


def test_the_button_shows_when_nothing_is_open(client):
    bilal = make("bilal")
    client.force_login(bilal.user)
    html = client.get("/dashboard/students/bilal/").content.decode()
    assert "Request mentor help" in html and 'action="/dashboard/help/"' in html


def test_privacy_page_explains_help_requests_and_private_notes(client):
    html = client.get("/dashboard/privacy/").content.decode()
    assert "Request mentor help" in html and "Only you and mentors can read it" in html
