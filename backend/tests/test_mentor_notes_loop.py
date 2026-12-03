"""Mentor dashboard Phase 2, part B: the chat spot-check link (C6) and a mentor's reply to a
weekly note (D2)."""
from datetime import UTC, date, datetime, timedelta

import pytest
from django.contrib.auth import get_user_model

from tracker.models import Student, TrackedRepo, WeeklyNote
from web import mentor

pytestmark = pytest.mark.django_db
NOW = datetime(2026, 12, 2, 12, tzinfo=UTC)
THIS_WEEK, LAST_WEEK = date(2026, 11, 30), date(2026, 11, 23)
SAVE = "/dashboard/notes/save/"
CHAT_LINK = "https://chatgpt.com/share/abc-123"


@pytest.fixture(autouse=True)
def frozen(monkeypatch):
    for module in ("web.note_views", "web.mentor_views", "web.views"):
        monkeypatch.setattr(f"{module}.timezone.now", lambda: NOW)


def make(name):
    user = get_user_model().objects.create_user(username=name)
    student = Student.objects.create(user=user, github_username=name,
                                     consented_at=NOW - timedelta(days=60))
    TrackedRepo.objects.create(student=student, full_name=f"org/{name}", hackatime_project="p")
    return student


def teacher():
    return get_user_model().objects.create_user(username="teacher", is_staff=True)


def note(student, week=THIS_WEEK, **fields):
    fields.setdefault("did", "x")
    return WeeklyNote.objects.create(student=student, week_of=week, **fields)


# --- C6: chat spot-check link -------------------------------------------------------------------

def test_student_adds_an_optional_chat_link(client):
    bilal = make("bilal")
    client.force_login(bilal.user)
    client.post(SAVE, {"did": "Read code", "blocked": "", "chat_link": f"  {CHAT_LINK} "})
    assert WeeklyNote.objects.get().chat_link == CHAT_LINK
    client.post(SAVE, {"did": "Read code", "blocked": ""})              # optional: removable
    assert WeeklyNote.objects.get().chat_link == ""
    client.post(SAVE, {"did": "", "blocked": "", "chat_link": CHAT_LINK})  # a link alone is a note
    assert WeeklyNote.objects.get().chat_link == CHAT_LINK


@pytest.mark.parametrize("bad", ["javascript:alert(1)", "chatgpt.com/share/x", "ftp://x.org/a",
                                 "https://" + "a" * 500 + ".com"])
def test_chat_link_must_be_a_web_address(client, bad):
    bilal = make("bilal")
    client.force_login(bilal.user)
    response = client.post(SAVE, {"did": "Read code", "chat_link": bad}, follow=True)
    assert "must be a web address" in response.content.decode()
    assert not WeeklyNote.objects.exists()


def test_chat_link_is_seen_only_by_the_student_and_mentors(client):
    bilal, asha = make("bilal"), make("asha")
    note(bilal, week=LAST_WEEK, chat_link=CHAT_LINK)
    page = "/dashboard/students/bilal/"
    client.force_login(asha.user)
    assert CHAT_LINK not in client.get(page).content.decode()
    client.force_login(bilal.user)
    assert CHAT_LINK in client.get(page).content.decode()
    client.force_login(teacher())
    assert CHAT_LINK in client.get(page).content.decode()
    assert CHAT_LINK in client.get("/dashboard/mentor/students/bilal/").content.decode()


def test_a_missing_chat_link_is_never_a_reason():
    bilal = make("bilal")
    note(bilal, did="Did things")
    assert {r.kind for r in mentor.cohort(NOW)[0].reasons} <= {"quiet", "no_pr"}


def test_mentor_marks_a_chat_checked_and_a_new_link_clears_it(client):
    bilal = make("bilal")
    n = note(bilal, chat_link=CHAT_LINK)
    mentor_user = teacher()
    client.force_login(mentor_user)
    client.post(f"/dashboard/mentor/weekly-notes/{n.pk}/chat/")
    n.refresh_from_db()
    assert n.chat_checked_by == mentor_user and n.chat_checked_at == NOW
    assert "Checked by teacher" in client.get("/dashboard/mentor/students/bilal/").content.decode()
    client.force_login(bilal.user)
    client.post(SAVE, {"did": "x", "chat_link": CHAT_LINK})                 # same link: stays
    assert WeeklyNote.objects.get().chat_checked_at is not None
    client.post(SAVE, {"did": "x", "chat_link": CHAT_LINK + "-new"})
    assert WeeklyNote.objects.get().chat_checked_at is None


def test_chat_checked_is_mentors_only_and_needs_a_link(client):
    bilal = make("bilal")
    with_link, without = note(bilal, chat_link=CHAT_LINK), note(bilal, week=LAST_WEEK)
    client.force_login(bilal.user)
    assert client.post(f"/dashboard/mentor/weekly-notes/{with_link.pk}/chat/").status_code == 403
    client.force_login(teacher())
    assert client.post(f"/dashboard/mentor/weekly-notes/{without.pk}/chat/").status_code == 404
    client.post(f"/dashboard/mentor/weekly-notes/{with_link.pk}/chat/", {"action": "uncheck"})
    assert WeeklyNote.objects.get(pk=with_link.pk).chat_checked_at is None


# --- D2: reply to a weekly note -----------------------------------------------------------------

def test_reply_shows_under_the_note_for_the_student_only(client):
    bilal, asha = make("bilal"), make("asha")
    n = note(bilal, week=LAST_WEEK, did="Wrote tests")
    before = WeeklyNote.objects.get(pk=n.pk).updated_at
    mentor_user = teacher()
    client.force_login(mentor_user)
    client.post(f"/dashboard/mentor/weekly-notes/{n.pk}/reply/", {"reply": "Nice <b>work</b>"})
    n.refresh_from_db()
    assert (n.reply, n.replied_by, n.replied_at) == ("Nice <b>work</b>", mentor_user, NOW)
    assert n.updated_at == before                                         # the student's edit time
    client.force_login(bilal.user)
    html = client.get("/dashboard/students/bilal/").content.decode()
    assert "Nice &lt;b&gt;work&lt;/b&gt;" in html and "Reply from teacher" in html
    client.force_login(asha.user)
    assert "Nice &lt;b&gt;work" not in client.get("/dashboard/students/bilal/").content.decode()


def test_this_weeks_reply_shows_under_the_students_own_form(client):
    bilal = make("bilal")
    note(bilal, reply="Pair Friday?", replied_at=NOW)
    client.force_login(bilal.user)
    html = client.get("/dashboard/students/bilal/").content.decode()
    assert html.index('action="/dashboard/notes/save/"') < html.index("Pair Friday?")


def test_reply_marks_the_open_blocker_handled_by_default(client):
    bilal = make("bilal")
    n = note(bilal, blocked="CI red")
    note(bilal, week=date(2026, 11, 16), blocked="Old, not in the queue")
    client.force_login(teacher())
    html = client.get("/dashboard/mentor/students/bilal/").content.decode()
    assert html.count('name="handled" value="yes" checked') == 1    # only the blocker that counts
    client.post(f"/dashboard/mentor/weekly-notes/{n.pk}/reply/", {"reply": "Rerun it", "handled": "yes"})
    n.refresh_from_db()
    assert n.handled_at == NOW and n.reply == "Rerun it"
    assert "blocked" not in {r.kind for r in mentor.cohort(NOW)[0].reasons}


def test_reply_can_leave_the_blocker_open(client):
    bilal = make("bilal")
    n = note(bilal, blocked="CI red")
    client.force_login(teacher())
    client.post(f"/dashboard/mentor/weekly-notes/{n.pk}/reply/", {"reply": "What error do you see?"})
    n.refresh_from_db()
    assert n.reply and n.handled_at is None
    assert "blocked" in {r.kind for r in mentor.cohort(NOW)[0].reasons}


def test_reply_is_replaced_or_removed_and_is_limited(client):
    bilal = make("bilal")
    n = note(bilal)
    client.force_login(teacher())
    url = f"/dashboard/mentor/weekly-notes/{n.pk}/reply/"
    client.post(url, {"reply": "First"})
    client.post(url, {"reply": "Second"})
    assert WeeklyNote.objects.get(pk=n.pk).reply == "Second"
    client.post(url, {"reply": "x" * (WeeklyNote.REPLY_LIMIT + 1)})
    assert WeeklyNote.objects.get(pk=n.pk).reply == "Second"
    client.post(url, {"reply": "  "})
    n.refresh_from_db()
    assert (n.reply, n.replied_at, n.replied_by) == ("", None, None)


def test_reply_is_mentors_only(client):
    bilal = make("bilal")
    n = note(bilal)
    client.force_login(bilal.user)
    assert client.post(f"/dashboard/mentor/weekly-notes/{n.pk}/reply/", {"reply": "x"}).status_code == 403
    assert WeeklyNote.objects.get(pk=n.pk).reply == ""


# --- Privacy ------------------------------------------------------------------------------------

def test_privacy_and_delete_pages_cover_chat_links_and_replies(client):
    bilal = make("bilal")
    note(bilal, chat_link=CHAT_LINK, reply="hi", replied_at=NOW)
    privacy = client.get("/dashboard/privacy/").content.decode()
    assert "spot-check" in privacy and "never opens it" in privacy and "reply" in privacy
    client.force_login(bilal.user)
    assert "chat links you shared, mentors' replies" in client.get("/dashboard/settings/delete/").content.decode()
    client.post("/dashboard/settings/delete/", {"confirm": "bilal"})
    assert not WeeklyNote.objects.exists()
