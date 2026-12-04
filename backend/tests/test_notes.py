"""J4 (#44): weekly notes, what I did. Only the student and mentors see them."""
from datetime import UTC, date, datetime

import pytest
from django.contrib.auth import get_user_model

from tracker.models import Student, WeeklyNote
from web import notes

pytestmark = pytest.mark.django_db
NOW = datetime(2026, 12, 2, 12, tzinfo=UTC)               # Wed 2 Dec, IST; the week of Mon 30 Nov
THIS_WEEK, LAST_WEEK = date(2026, 11, 30), date(2026, 11, 23)


def make(name, consented=True):
    user = get_user_model().objects.create_user(username=name)
    return Student.objects.create(user=user, github_username=name,
                                  consented_at=NOW if consented else None)


@pytest.fixture
def clock(monkeypatch):
    def set_now(moment):
        monkeypatch.setattr("web.note_views.timezone.now", lambda: moment)
        monkeypatch.setattr("web.views.timezone.now", lambda: moment)
    set_now(NOW)
    return set_now


@pytest.fixture
def asha(client, clock):
    student = make("asha")
    client.force_login(student.user)
    return student


def save(client, **fields):
    return client.post("/dashboard/notes/save/", fields)


def test_weeks_are_monday_to_sunday_in_ist():
    assert notes.monday(datetime(2026, 12, 6, 18, 29, tzinfo=UTC)) == THIS_WEEK   # Sun 23:59 IST
    assert notes.monday(datetime(2026, 12, 6, 18, 30, tzinfo=UTC)) == date(2026, 12, 7)  # Mon 00:00 IST


def test_add_then_edit_this_weeks_note(client, asha):
    response = save(client, did="Opened PR #12")
    assert response.status_code == 302 and response["Location"].endswith("/students/asha/#notes")
    save(client, did="Opened PR #12\r\n\r\n\r\nand fixed the tests  ", blocked="Ignored now")
    note = WeeklyNote.objects.get(student=asha)
    assert (note.week_of, note.did, note.blocked) == (
        THIS_WEEK, "Opened PR #12\n\nand fixed the tests", "")


def test_editing_keeps_an_older_notes_blocker_text(client, asha):
    WeeklyNote.objects.create(student=asha, week_of=THIS_WEEK, did="x", blocked="Written before")
    save(client, did="y")
    assert WeeklyNote.objects.get().blocked == "Written before"


def test_past_weeks_are_read_only(client, asha, clock):
    WeeklyNote.objects.create(student=asha, week_of=LAST_WEEK, did="Old work")
    save(client, did="New", week_of="2026-11-23")              # no way to name a week
    assert WeeklyNote.objects.get(student=asha, week_of=LAST_WEEK).did == "Old work"
    assert WeeklyNote.objects.get(student=asha, week_of=THIS_WEEK).did == "New"
    clock(datetime(2026, 12, 7, 4, tzinfo=UTC))                # next Monday
    save(client, did="Next week")
    assert WeeklyNote.objects.get(student=asha, week_of=THIS_WEEK).did == "New"
    assert WeeklyNote.objects.filter(student=asha).count() == 3


def test_empty_note_is_refused_or_removes_this_weeks(client, asha):
    save(client, did="  ", blocked="Can't run tests")             # a hitch alone isn't a note now
    assert not WeeklyNote.objects.exists()
    save(client, did="Read code")
    save(client, did="")
    assert not WeeklyNote.objects.exists()


def test_too_long_is_refused(client, asha):
    save(client, did="x" * (WeeklyNote.LIMIT + 1))
    assert not WeeklyNote.objects.exists()


def test_you_can_only_write_your_own(client, asha):
    bilal = make("bilal")
    client.force_login(bilal.user)
    save(client, did="Mine", student="asha")
    assert list(WeeklyNote.objects.values_list("student__github_username", flat=True)) == ["bilal"]


def test_needs_sign_in_and_consent(client, clock):
    assert save(client, did="x").status_code == 302                       # to sign-in
    pending = make("pending", consented=False)
    client.force_login(pending.user)
    assert save(client, did="x").status_code == 404
    assert client.get("/dashboard/notes/save/").status_code == 405


def test_member_page_shows_notes_escaped(client, asha):
    WeeklyNote.objects.create(student=asha, week_of=LAST_WEEK, did="Read <script>x</script>\nthen wrote",
                              blocked="CI down")
    WeeklyNote.objects.create(student=asha, week_of=THIS_WEEK, did="This week's work")
    mine = client.get("/dashboard/students/asha/").content.decode()
    assert 'action="/dashboard/notes/save/"' in mine and ">This week&#x27;s work</textarea>" in mine
    assert "Read &lt;script&gt;x&lt;/script&gt;<br>then wrote" in mine and "<script>x" not in mine
    viewer = make("bilal")
    client.force_login(viewer.user)
    theirs = client.get("/dashboard/students/asha/").content.decode()
    assert "Weekly notes" not in theirs and "This week&#x27;s work" not in theirs   # private now
    client.force_login(get_user_model().objects.create_user(username="teacher", is_staff=True))
    mentors = client.get("/dashboard/students/asha/").content.decode()
    assert "notes/save" not in mentors
    assert mentors.index("This week&#x27;s work") < mentors.index("CI down")       # newest first


def test_delete_my_data_removes_notes(client, asha):
    WeeklyNote.objects.create(student=asha, week_of=LAST_WEEK, did="x")
    assert "1</b> weekly note" in client.get("/dashboard/settings/delete/").content.decode()
    client.post("/dashboard/settings/delete/", {"confirm": "asha"})
    assert not WeeklyNote.objects.exists()
