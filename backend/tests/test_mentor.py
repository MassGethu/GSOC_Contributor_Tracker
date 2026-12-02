"""M1 (#51): the mentor view, who needs a look this week."""
from datetime import UTC, datetime, timedelta

import pytest
from django.contrib.auth import get_user_model

from tracker.models import ActivityInterval, Document, PullRequest, Student, TrackedRepo
from web import mentor

pytestmark = pytest.mark.django_db
NOW = datetime(2026, 12, 2, 12, tzinfo=UTC)
DAY = timedelta(days=1)


def make(name, consented=True):
    user = get_user_model().objects.create_user(username=name)
    student = Student.objects.create(user=user, github_username=name,
                                     consented_at=NOW - 60 * DAY if consented else None)
    TrackedRepo.objects.create(student=student, full_name=f"org/{name}", hackatime_project="p")
    return student


def active(student, when, kind="human"):
    ActivityInterval.objects.create(student=student, repo=student.repos.first(), source="hackatime",
                                    kind=kind, start=when - timedelta(hours=1), end=when,
                                    ref=f"{kind}{when:%m%d%H}".ljust(64, "x"))


def pr(student, number, created, merged=None):
    return PullRequest.objects.create(repo=student.repos.first(), number=number, title=f"PR {number}",
                                      url=f"https://github.com/org/x/pull/{number}",
                                      state="merged" if merged else "open",
                                      created_at=created, merged_at=merged)


def teacher():
    return get_user_model().objects.create_user(username="teacher", is_staff=True)


@pytest.fixture
def group():
    asha, bilal, chen, dev = make("asha"), make("bilal"), make("chen"), make("dev")
    active(asha, NOW - 9 * DAY)                    # quiet: last active 9 days ago
    active(asha, NOW - DAY, kind="agent")          # agent time doesn't count as activity
    active(bilal, NOW - DAY)
    old = pr(bilal, 3, NOW - 20 * DAY, merged=NOW - 2 * DAY)        # merged this week
    pr(bilal, 4, NOW - 3 * DAY)                                       # opened this week
    pr(bilal, 1, NOW - 30 * DAY, merged=NOW - 25 * DAY)               # old: not shown
    Document.objects.create(student=bilal, pull_request=old, title="Notes on #3", google_id="d" * 30,
                            summary="Adds retries to the sync.", summary_state="ok", text_read_at=NOW)
    old_doc = Document.objects.create(student=bilal, title="Old", google_id="e" * 30)
    Document.objects.filter(pk=old_doc.pk).update(added_at=NOW - 10 * DAY)
    active(chen, NOW - 2 * DAY)                    # active, nothing new: calm
    make("hidden", consented=False)
    return asha, bilal, chen, dev


def test_who_needs_a_look(group):
    looks, dates, start = mentor.looks(NOW)
    by = {look.student.github_username: look for look in looks}
    assert list(by) == ["asha", "bilal", "chen", "dev"]                 # alphabetical, consented only
    assert by["asha"].quiet and not by["bilal"].quiet and not by["chen"].quiet
    assert by["dev"].quiet and by["dev"].last_active is None            # never active
    assert [d.title for d in by["bilal"].docs] == ["Notes on #3"]
    assert [p.number for p in by["bilal"].merged] == [3] and [p.number for p in by["bilal"].opened] == [4]
    assert [p.number for p in by["bilal"].prs] == [3, 4]
    assert [look.flagged for look in looks] == [True, True, False, True]


def test_the_page(client, monkeypatch, group):
    monkeypatch.setattr("web.mentor_views.timezone.now", lambda: NOW)
    client.force_login(teacher())
    html = client.get("/dashboard/mentor/").content.decode()
    assert "Who needs a look" in html and "<strong>1</strong> new doc" in html
    assert "<strong>2</strong> quiet" in html
    assert "Quiet · last active" in html and "No activity yet" in html
    assert "Adds retries to the sync." in html and "AI summary" in html
    assert 'href="https://github.com/org/x/pull/3"' in html and "pull/1\"" not in html
    calm = html.split("Nothing to flag:")[1]
    assert ">chen</a>" in calm and ">asha<" not in calm
    assert html.index(">asha</a>") < html.index(">bilal</a>") < html.index(">dev</a>")
    assert ">hidden<" not in html


def test_mentors_only(client, group):
    assert client.get("/dashboard/mentor/").status_code == 302           # sign in first
    pending = make("pending", consented=False)
    client.force_login(pending.user)
    assert client.get("/dashboard/mentor/").status_code == 403
    client.force_login(group[0].user)                                     # a consented student
    assert client.get("/dashboard/mentor/").status_code == 403
    staff = get_user_model().objects.create_user(username="mentor", is_staff=True)
    client.force_login(staff)
    assert client.get("/dashboard/mentor/").status_code == 200


def test_blockers_this_week_else_last_week(group):
    from datetime import date

    from tracker.models import WeeklyNote
    asha, bilal, chen, dev = group
    this_week, last_week = date(2026, 11, 30), date(2026, 11, 23)
    WeeklyNote.objects.create(student=asha, week_of=last_week, did="x", blocked="Old blocker")
    WeeklyNote.objects.create(student=asha, week_of=this_week, did="x", blocked="Waiting on review")
    WeeklyNote.objects.create(student=chen, week_of=last_week, did="x", blocked="No access to CI")
    WeeklyNote.objects.create(student=dev, week_of=last_week, did="x", blocked="Was stuck")
    WeeklyNote.objects.create(student=dev, week_of=this_week, did="Unstuck now")   # resolved
    WeeklyNote.objects.create(student=bilal, week_of=date(2026, 11, 16), did="x", blocked="Too old")
    by = {look.student.github_username: look for look in mentor.looks(NOW)[0]}
    assert by["asha"].blocker.blocked == "Waiting on review"
    assert by["chen"].blocker.week_of == last_week and by["chen"].flagged    # calm otherwise
    assert by["dev"].blocker is None and by["bilal"].blocker is None


def test_the_page_shows_blockers_first(client, monkeypatch, group):
    from datetime import date

    from tracker.models import WeeklyNote
    monkeypatch.setattr("web.mentor_views.timezone.now", lambda: NOW)
    WeeklyNote.objects.create(student=group[2], week_of=date(2026, 11, 23), did="x",
                              blocked="No <b>access</b> to CI")
    client.force_login(teacher())
    html = client.get("/dashboard/mentor/").content.decode()
    assert "<strong>1</strong> blocked" in html and "last week, no note yet this week" in html
    assert "No &lt;b&gt;access&lt;/b&gt; to CI" in html
    assert "Nothing to flag:" not in html          # chen was the only calm member; now blocked
    assert 'href="/dashboard/students/chen/#notes"' in html
