"""The mentor dashboard: needs-attention queue (B1), cohort table (B2), student file (C1),
repeated hitches (C2), private mentor notes (D1) and handled help requests (D3)."""
from datetime import UTC, date, datetime, timedelta

import pytest
from django.contrib.auth import get_user_model

from tracker.models import (ActivityInterval, Document, HelpRequest, Mentor, MentorNote,
                            PullRequest, Student, TrackedRepo, WeeklyNote)
from web import mentor

pytestmark = pytest.mark.django_db
NOW = datetime(2026, 12, 2, 12, tzinfo=UTC)          # a Wednesday; IST week starts Mon 30 Nov
DAY, H = timedelta(days=1), timedelta(hours=1)
THIS_WEEK, LAST_WEEK = date(2026, 11, 30), date(2026, 11, 23)
HOME = "/dashboard/mentor/"


@pytest.fixture(autouse=True)
def frozen(monkeypatch):
    monkeypatch.setattr("web.mentor_views.timezone.now", lambda: NOW)


def make(name, consented=True, joined=60):
    user = get_user_model().objects.create_user(username=name)
    student = Student.objects.create(user=user, github_username=name,
                                     consented_at=NOW - joined * DAY if consented else None)
    TrackedRepo.objects.create(student=student, full_name=f"org/{name}", hackatime_project="p")
    return student


_refs = iter(range(10_000))


def work(student, ended_ago, hours=1.0, source="hackatime", kind="human"):
    end = NOW - ended_ago
    ActivityInterval.objects.create(student=student, repo=student.repos.first(), source=source,
                                    kind=kind, start=end - hours * H, end=end,
                                    ref=f"r{next(_refs)}".ljust(64, "x"))


def steady(student, hours_per_week=6, weeks=(1, 2, 3)):
    """`hours_per_week` in each of the given past weeks (1 = the 7 days before the last 7)."""
    for w in weeks:
        work(student, (7 * w + 2) * DAY, hours=hours_per_week)


def pr(student, number, created_ago, merged_ago=None):
    return PullRequest.objects.create(
        repo=student.repos.first(), number=number, title=f"PR {number}",
        url=f"https://github.com/org/x/pull/{number}", state="merged" if merged_ago else "open",
        created_at=NOW - created_ago, merged_at=NOW - merged_ago if merged_ago else None)


def note(student, week, did="x", blocked=""):
    return WeeklyNote.objects.create(student=student, week_of=week, did=did, blocked=blocked)


def ask(student, message, ago=DAY, handled=False):
    req = HelpRequest.objects.create(student=student, message=message)
    HelpRequest.objects.filter(pk=req.pk).update(created_at=NOW - ago,
                                                 handled_at=NOW if handled else None)
    req.refresh_from_db()
    return req


def teacher():
    return get_user_model().objects.create_user(username="teacher", is_staff=True)


def entries(**kw):
    return {e.student.github_username: e for e in mentor.cohort(NOW, **kw)}


# --- Weekly totals ---------------------------------------------------------------------------

def test_weeks_are_seven_ist_days_ending_today():
    bounds = mentor.week_bounds(NOW)
    assert len(bounds) == mentor.WEEKS and bounds[-1][1] == NOW
    assert bounds[-1][0].isoformat() == "2026-11-26T00:00:00+05:30"     # members-table window
    assert all(b[1] == nxt[0] for b, nxt in zip(bounds, bounds[1:]))


def test_weekly_totals_count_each_minute_once_and_ignore_agents():
    asha = make("asha")
    work(asha, DAY, hours=2, source="hackatime")
    work(asha, DAY, hours=1, source="chatgpt")                  # overlaps the editor hour
    work(asha, DAY, hours=5, source="claude_code", kind="agent")  # agent time is not activity
    assert entries()["asha"].this_week == 2 * H


# --- The four reasons --------------------------------------------------------------------------

def test_quiet_after_seven_days_or_never_active():
    asha = make("asha")
    make("bilal")
    work(asha, 9 * DAY)
    work(asha, DAY, kind="agent")                    # an agent running alone doesn't count
    by = entries()
    assert [r.label for r in by["asha"].reasons if r.kind == "quiet"] == ["Quiet 9 days"]
    assert [r.label for r in by["bilal"].reasons if r.kind == "quiet"] == ["No activity yet"]


def test_dropping_compares_only_with_their_own_usual_week():
    busy, light, steady_one = make("busy"), make("light"), make("steady")
    steady(busy, 10)
    work(busy, DAY, hours=3)                          # 3 h against their usual 10 h: down
    steady(light, 1)
    work(light, DAY, hours=0.2)                       # usual under 2 h: too small to call
    steady(steady_one, 6)
    work(steady_one, DAY, hours=5)                    # 5 h against 6 h: fine
    by = entries()
    assert "dropping" in [r.kind for r in by["busy"].reasons]
    assert by["busy"].usual == 10 * H and by["busy"].trend == "down"
    assert "dropping" not in [r.kind for r in by["light"].reasons]
    assert "dropping" not in [r.kind for r in by["steady"].reasons]


def test_quiet_students_are_not_also_flagged_as_dropping():
    asha = make("asha")
    steady(asha, 10, weeks=(2, 3))
    work(asha, 8 * DAY, hours=10)
    kinds = [r.kind for r in entries()["asha"].reasons]
    assert "quiet" in kinds and "dropping" not in kinds


def test_no_pr_in_three_weeks_but_not_for_newcomers():
    old, recent, newcomer = make("old"), make("recent"), make("newcomer", joined=10)
    for s in (old, recent, newcomer):
        work(s, DAY)
    pr(old, 1, 30 * DAY, merged_ago=25 * DAY)
    pr(recent, 2, 5 * DAY)
    by = entries()
    assert [r.label for r in by["old"].reasons] == ["No PR in 3 weeks"]
    assert by["recent"].reasons == [] and by["newcomer"].reasons == []


def test_an_open_help_request_tops_the_queue_until_handled():
    asha, bilal, chen = (make(n) for n in ("asha", "bilal", "chen"))
    for s in (asha, bilal, chen):
        work(s, DAY)
        pr(s, 1, DAY)
    ask(asha, "Waiting on review", ago=2 * DAY)
    ask(bilal, "Old one", ago=20 * DAY, handled=True)
    note(chen, THIS_WEEK, did="x", blocked="Written in an old-style note")   # notes don't flag
    by = entries()
    assert by["asha"].help.message == "Waiting on review"
    assert [(r.kind, r.label, r.detail) for r in by["asha"].reasons] == [("help", "Asked for help", "2 days ago")]
    assert by["bilal"].help is None and by["chen"].help is None
    assert [e.student.github_username for e in mentor.queue(mentor.cohort(NOW))] == ["asha"]
    HelpRequest.objects.update(handled_at=NOW)
    assert mentor.queue(mentor.cohort(NOW)) == []


def test_an_old_request_stays_until_handled():
    asha = make("asha")
    work(asha, DAY)
    pr(asha, 1, DAY)
    ask(asha, "Can't build the docs", ago=30 * DAY)
    assert entries()["asha"].reasons[0].detail == "30 days ago"


def test_note_status_is_just_written_or_not():
    asha, bilal = make("asha"), make("bilal")
    note(asha, THIS_WEEK, did="x", blocked="old style")
    by = entries()
    assert (by["asha"].note_status, by["bilal"].note_status) == ("written", "none")


# --- Repeating hitches (C2) --------------------------------------------------------------------

@pytest.mark.parametrize("earlier, later, same", [
    ("Can't run the test suite locally, Postgres fixtures fail",
     "Test suite failing locally on the Postgres fixture", True),
    ("Waiting on review", "Still waiting for a review from the maintainer", True),
    ("Dev server won't start", "Not sure which issue to pick next", False),
    ("", "Anything", False),
])
def test_echoes(earlier, later, same):
    assert mentor.echoes(earlier, later) is same


def test_asked_again_ranks_above_a_first_request():
    asha, bilal = make("asha"), make("bilal")
    for s in (asha, bilal):
        work(s, DAY)
        pr(s, 1, DAY)
    ask(asha, "Dev server won't start", ago=DAY)
    ask(bilal, "Postgres fixtures fail in the test suite", ago=16 * DAY, handled=True)
    ask(bilal, "Opened a draft, how do I ask for review?", ago=9 * DAY, handled=True)
    ask(bilal, "Test suite: Postgres fixtures still fail", ago=2 * DAY)
    by = entries()
    assert by["bilal"].asked_again and not by["asha"].asked_again
    assert by["bilal"].reasons[0].label == "Asked again"
    assert [e.student.github_username for e in mentor.queue(mentor.cohort(NOW))] == ["bilal", "asha"]


# --- Ranking ------------------------------------------------------------------------------------

def test_queue_ranks_by_need_never_by_hours():
    names = ["ann", "bo", "cy", "di", "ed"]
    ann, bo, cy, di, ed = (make(n) for n in names)
    work(ann, 9 * DAY)                                   # quiet (+ no PR)
    steady(bo, 10)
    work(bo, DAY, hours=2)                               # dropping (+ no PR)
    work(cy, DAY, hours=40)                              # lots of hours, only no PR
    work(di, DAY, hours=0.5)
    ask(di, "Stuck")                                     # asked for help (+ no PR)
    work(ed, DAY)
    pr(ed, 1, DAY)                                       # nothing to flag
    order = [e.student.github_username for e in mentor.queue(mentor.cohort(NOW))]
    assert order == ["di", "ann", "bo", "cy"]


# --- Pages --------------------------------------------------------------------------------------

def test_home_shows_the_queue_then_everyone_alphabetically(client):
    asha, bilal = make("asha"), make("bilal")
    make("hidden", consented=False)
    work(asha, DAY, hours=2)
    pr(asha, 1, DAY)
    ask(bilal, "No <b>access</b> to CI")
    Document.objects.create(student=asha, title="Retry notes", google_id="d" * 30,
                            summary="Adds retries.", summary_state="ok", text_read_at=NOW)
    client.force_login(teacher())
    html = client.get(HOME).content.decode()
    assert "<strong>1</strong> of 2 needs a look" in html
    assert "No &lt;b&gt;access&lt;/b&gt; to CI" in html and "Mark handled" in html
    assert "Retry notes" in html and "Adds retries." in html
    table = html.split('id="cohort-title"')[1]
    assert table.index(">asha</a>") < table.index(">bilal</a>") and ">hidden<" not in html
    assert "2 h 00 m" in table


def test_home_says_so_plainly_when_nobody_needs_you(client):
    asha = make("asha")
    work(asha, DAY)
    pr(asha, 1, DAY)
    client.force_login(teacher())
    html = client.get(HOME).content.decode()
    assert "Nobody needs you this week." in html and 'class="queue"' not in html


def test_home_scope_my_students_and_everyone(client):
    asha = make("asha")
    make("bilal")
    senior = make("senior")
    Mentor.objects.create(github_username="senior").students.add(asha)
    client.force_login(senior.user)
    mine = client.get(HOME).content.decode()
    assert ">asha</a>" in mine and ">bilal</a>" not in mine
    everyone = client.get(HOME + "?all=1").content.decode()
    assert ">asha</a>" in everyone and ">bilal</a>" in everyone


def test_student_file(client):
    bilal = make("bilal")
    work(bilal, DAY, hours=2)
    work(bilal, 8 * DAY, hours=9)
    p = pr(bilal, 7, 20 * DAY, merged_ago=10 * DAY)
    Document.objects.create(student=bilal, pull_request=p, title="Design of #7", google_id="e" * 30,
                            summary="Explains the cache.", summary_state="ok", text_read_at=NOW)
    ask(bilal, "Postgres fixtures fail in the test suite", ago=9 * DAY, handled=True)
    ask(bilal, "Test suite Postgres fixtures still fail")
    note(bilal, THIS_WEEK, did="Read code")
    client.force_login(teacher())
    html = client.get(f"{HOME}students/bilal/").content.decode()
    assert "Again, like 23 Nov" in html and "Help requests" in html
    assert "Design of #7" in html and "Explains the cache." in html
    assert "Last 7 days" in html and "9 h 00 m" in html and "2 h 00 m" in html
    assert "Journey" in html and "First merged pull request" in html
    assert html.count("Mark handled") == 1 and html.count("Reopen") == 1
    assert html.count('name="handled" value="yes" checked') == 1      # only on the open one


def test_student_file_access(client):
    make("bilal")
    make("pending", consented=False)
    assert client.get(f"{HOME}students/bilal/").status_code == 302
    client.force_login(make("asha").user)
    assert client.get(f"{HOME}students/bilal/").status_code == 403
    client.force_login(teacher())
    assert client.get(f"{HOME}students/pending/").status_code == 404
    assert client.get(f"{HOME}students/nobody/").status_code == 404


# --- Mark handled (D3) and reply ---------------------------------------------------------------

def test_mark_handled_records_who_and_when_then_reopen(client):
    bilal = make("bilal")
    req = ask(bilal, "CI red")
    mentor_user = teacher()
    client.force_login(mentor_user)
    r = client.post(f"{HOME}help/{req.pk}/", {"action": "handled", "next": HOME + "?all=1"})
    assert r.url == HOME + "?all=1"
    req.refresh_from_db()
    assert req.handled_by == mentor_user and req.handled_at == NOW
    assert entries()["bilal"].help is None
    html = client.get(f"{HOME}students/bilal/").content.decode()
    assert "Handled by teacher" in html and "Reopen" in html
    client.post(f"{HOME}help/{req.pk}/", {"action": "reopen"})
    req.refresh_from_db()
    assert req.handled_at is None and req.handled_by is None


def test_mark_handled_is_mentors_only_and_ignores_foreign_next(client):
    bilal = make("bilal")
    req = ask(bilal, "CI red")
    client.force_login(bilal.user)
    assert client.post(f"{HOME}help/{req.pk}/").status_code == 403
    client.force_login(teacher())
    assert client.post(f"{HOME}help/{req.pk}/", {"next": "https://evil.example/"}).url == HOME
    assert client.get(f"{HOME}help/{req.pk}/").status_code == 405
    assert client.post(f"{HOME}help/9999/").status_code == 404


def test_reply_marks_it_handled_by_default_or_leaves_it_open(client):
    bilal = make("bilal")
    first, second = ask(bilal, "CI red", ago=3 * DAY), ask(bilal, "Docs build")
    client.force_login(teacher())
    client.post(f"{HOME}help/{first.pk}/reply/", {"reply": "Rerun it", "handled": "yes"})
    first.refresh_from_db()
    assert (first.reply, first.replied_at, first.handled_at) == ("Rerun it", NOW, NOW)
    client.post(f"{HOME}help/{second.pk}/reply/", {"reply": "What error do you see?"})
    second.refresh_from_db()
    assert second.reply and second.handled_at is None
    client.post(f"{HOME}help/{second.pk}/reply/", {"reply": "x" * (HelpRequest.LIMIT + 1)})
    assert HelpRequest.objects.get(pk=second.pk).reply == "What error do you see?"
    client.post(f"{HOME}help/{second.pk}/reply/", {"reply": " "})
    assert HelpRequest.objects.get(pk=second.pk).reply == ""
    client.force_login(bilal.user)
    assert client.post(f"{HOME}help/{second.pk}/reply/", {"reply": "x"}).status_code == 403


def test_the_old_blocker_route_is_gone(client):
    client.force_login(teacher())
    assert client.post(f"{HOME}blockers/1/").status_code == 404


# --- Private mentor notes (D1) ------------------------------------------------------------------

def test_private_notes_are_for_mentors_only(client):
    bilal = make("bilal")
    mentor_user = teacher()
    client.force_login(mentor_user)
    client.post(f"{HOME}students/bilal/notes/add/", {"text": "Pairing on <fixtures> Friday"})
    saved = MentorNote.objects.get()
    assert saved.author == mentor_user and saved.student == bilal
    assert "Pairing on &lt;fixtures&gt; Friday" in client.get(f"{HOME}students/bilal/").content.decode()
    client.force_login(bilal.user)
    assert "Pairing on" not in client.get("/dashboard/students/bilal/").content.decode()
    assert client.post(f"{HOME}students/bilal/notes/add/", {"text": "x"}).status_code == 403


def test_private_note_limits(client):
    make("bilal")
    client.force_login(teacher())
    client.post(f"{HOME}students/bilal/notes/add/", {"text": "   "})
    client.post(f"{HOME}students/bilal/notes/add/", {"text": "x" * (MentorNote.LIMIT + 1)})
    assert MentorNote.objects.count() == 0


def test_only_the_author_or_staff_deletes_a_note(client):
    bilal = make("bilal")
    senior = make("senior")
    Mentor.objects.create(github_username="senior")
    other = make("other")
    Mentor.objects.create(github_username="other")
    n = MentorNote.objects.create(student=bilal, author=senior.user, text="mine")
    client.force_login(other.user)
    client.post(f"{HOME}notes/{n.pk}/delete/")
    assert MentorNote.objects.filter(pk=n.pk).exists()
    client.force_login(senior.user)
    client.post(f"{HOME}notes/{n.pk}/delete/")
    assert not MentorNote.objects.filter(pk=n.pk).exists()


def test_deleting_my_data_deletes_mentor_notes_and_handled_records(client):
    bilal = make("bilal")
    mentor_user = teacher()
    MentorNote.objects.create(student=bilal, author=mentor_user, text="private")
    note(bilal, THIS_WEEK, did="x")
    ask(bilal, "help", handled=True)
    client.force_login(bilal.user)
    page = client.get("/dashboard/settings/delete/").content.decode()
    assert "Any private notes mentors kept about you" in page and "1</b> help request" in page
    client.post("/dashboard/settings/delete/", {"confirm": "bilal"})
    assert not MentorNote.objects.exists() and not WeeklyNote.objects.exists()
    assert not HelpRequest.objects.exists()


def test_a_leaving_mentor_keeps_their_notes_unsigned():
    bilal = make("bilal")
    mentor_user = teacher()
    MentorNote.objects.create(student=bilal, author=mentor_user, text="kept")
    mentor_user.delete()
    assert MentorNote.objects.get().author is None


def test_privacy_page_tells_students_about_mentor_notes(client):
    html = client.get("/dashboard/privacy/").content.decode()
    assert "What mentors keep" in html and "Only mentors can read them" in html
