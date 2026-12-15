"""B5: the members dashboard numbers and pages."""
from datetime import UTC, datetime, timedelta
from html import unescape

import pytest
from django.contrib.auth import get_user_model

from core.intervals import IST
from tracker.models import ActivityInterval, PullRequest, Student, TrackedRepo
from web import dashboard

pytestmark = pytest.mark.django_db
NOW = datetime(2026, 12, 2, 18, 0, tzinfo=IST)          # Wed 2 Dec, 18:00 IST
TODAY = NOW.date()
M = timedelta(minutes=1)


def ist(day_offset, hh, mm=0):
    d = TODAY + timedelta(days=day_offset)
    return datetime(d.year, d.month, d.day, hh, mm, tzinfo=IST)


def make_student(name, consented=True, repo=None, staff=False):
    user = get_user_model().objects.create_user(username=name, is_staff=staff)
    student = Student.objects.create(user=user, github_username=name,
                                     consented_at=NOW if consented else None)
    TrackedRepo.objects.create(student=student, full_name=repo or f"org/{name}-repo",
                               hackatime_project="p")
    return student


def add(student, source, start, minutes, kind="human", ref="r"):
    ActivityInterval.objects.create(student=student, repo=student.repos.first(), source=source,
                                    kind=kind, start=start, end=start + minutes * M,
                                    ref=(ref * 64)[:64])


# --- Numbers ----------------------------------------------------------------------------------

def test_per_source_columns_and_deduplicated_total():
    asha = make_student("asha")
    add(asha, "hackatime", ist(0, 10), 60)              # editor 10:00-11:00
    add(asha, "chatgpt", ist(0, 10, 30), 60, ref="a")   # chat 10:30-11:30 (overlaps editor)
    add(asha, "gemini", ist(0, 11), 30, ref="b")        # chat 11:00-11:30 (overlaps chatgpt)
    add(asha, "claude_code", ist(-2, 9), 20, ref="c")   # agents, two days ago
    [row], _, _ = dashboard.members(NOW)
    assert row.by_group == {"editor": 60 * M, "chat": 60 * M, "agent": 20 * M}
    assert row.total == 110 * M                         # 10:00-11:30 + 20 min
    assert row.total <= sum(row.by_group.values(), timedelta())
    assert row.active_days == 2


def test_agent_kind_never_counts_as_effort():
    asha = make_student("asha")
    add(asha, "codex", ist(0, 9), 45, kind="agent")
    [row], _, _ = dashboard.members(NOW)
    assert row.total == timedelta() and row.active_days == 0


def test_window_is_last_seven_ist_days_and_clips_edges():
    asha = make_student("asha")
    add(asha, "hackatime", ist(-7, 23, 30), 60)         # 23:30 eight days ago -> 30 min inside
    add(asha, "hackatime", ist(-10, 9), 60, ref="x")    # entirely outside
    [row], dates, _ = dashboard.members(NOW)
    assert dates[0] == TODAY - timedelta(days=6) and dates[-1] == TODAY
    assert row.total == 30 * M
    assert row.days[0].total == 30 * M


def test_days_split_at_ist_midnight():
    asha = make_student("asha")
    add(asha, "chatgpt", ist(-1, 23, 40), 40)           # 23:40-00:20
    [row], _, _ = dashboard.members(NOW)
    assert [d.total for d in row.days[-2:]] == [20 * M, 20 * M]


def test_strip_segments_place_blocks_on_the_day():
    asha = make_student("asha")
    add(asha, "hackatime", ist(0, 12), 360)             # 12:00-18:00 = 50%..75%
    row, _ = dashboard.member(asha, NOW)
    [segment] = row.days[-1].segments
    assert (segment.group, segment.left, segment.width) == ("editor", 50.0, 25.0)


def test_rows_are_alphabetical_never_by_hours():
    for name, minutes in [("zara", 300), ("Asha", 5), ("bilal", 60)]:
        add(make_student(name), "hackatime", ist(0, 9), minutes, ref=name[0])
    rows, _, _ = dashboard.members(NOW)
    assert [r.student.github_username for r in rows] == ["Asha", "bilal", "zara"]


def test_unconsented_students_are_not_listed():
    make_student("asha")
    make_student("ghost", consented=False)
    rows, _, _ = dashboard.members(NOW)
    assert [r.student.github_username for r in rows] == ["asha"]


def test_last_active_looks_beyond_the_week():
    asha = make_student("asha")
    add(asha, "hackatime", ist(-20, 9), 30)
    [row], _, _ = dashboard.members(NOW)
    assert row.total == timedelta() and row.last_active == ist(-20, 9, 30)


def test_shared_bar_scale_has_a_floor():
    asha = make_student("asha")
    add(asha, "hackatime", ist(0, 9), 10)
    _, _, scale = dashboard.members(NOW)
    assert scale == timedelta(hours=2)
    add(asha, "chatgpt", ist(-1, 9), 300, ref="z")
    _, _, scale = dashboard.members(NOW)
    assert scale == timedelta(hours=5)


def test_latest_pr_is_the_newest_across_repos(django_assert_max_num_queries):
    asha = make_student("asha")
    two = TrackedRepo.objects.create(student=asha, full_name="org/two", hackatime_project="t")
    PullRequest.objects.create(repo=two, number=9, title="b", state="open",
                               url="https://github.com/org/two/pull/9", created_at=ist(0, 8))
    PullRequest.objects.create(repo=asha.repos.get(full_name="org/asha-repo"), number=3, title="a",
                               state="merged", url="https://github.com/org/asha-repo/pull/3",
                               created_at=ist(-2, 8), merged_at=ist(-1, 8))
    with django_assert_max_num_queries(5):            # PRs are prefetched, not one query per row
        [row], _, _ = dashboard.members(NOW)
        assert row.latest_pr.number == 9
        assert [pr.number for pr in row.prs] == [9, 3]


# --- Pages ----------------------------------------------------------------------------------

@pytest.fixture
def viewer(client, monkeypatch):
    monkeypatch.setattr("web.views.timezone.now", lambda: NOW)    # pages see the test's clock
    me = make_student("viewer")
    client.force_login(me.user)
    return client


def test_dashboard_needs_login(client):
    assert client.get("/dashboard/").url.startswith("/dashboard/sign-in/")


def test_dashboard_needs_consent_or_staff(client):
    ghost = make_student("ghost", consented=False)
    client.force_login(ghost.user)
    assert client.get("/dashboard/").url == "/dashboard/privacy/"
    staff = get_user_model().objects.create_user(username="mentor", is_staff=True)
    client.force_login(staff)
    assert client.get("/dashboard/").status_code == 200


def test_dashboard_lists_members_alphabetically_with_disclaimer(viewer):
    for name in ["zara", "asha"]:
        add(make_student(name), "hackatime", ist(0, 9), 30, ref=name[0])
    html = unescape(viewer.get("/dashboard/").content.decode())
    assert html.index(">asha</a>") < html.index(">viewer</a>") < html.index(">zara</a>")
    assert "Self-reported engagement signals, not verified productive hours." in html
    assert "/dashboard/students/asha/" in html


def test_student_page(viewer):
    asha = make_student("asha")
    add(asha, "hackatime", ist(0, 9), 90)
    html = unescape(viewer.get("/dashboard/students/asha/").content.decode())
    assert "asha" in html and "1 h 30 m" in html


def test_member_pie_distinguishes_small_sources_from_no_activity(viewer):
    asha = make_student("asha")
    url = "/dashboard/students/asha/"
    assert "No activity recorded." in viewer.get(url).content.decode()

    add(asha, "hackatime", ist(0, 9), 120)
    editor_only = viewer.get(url).content.decode()
    assert 'class="source-pie-label editor whole-pie">100%' in editor_only

    add(asha, "chatgpt", ist(0, 9), 0.05)
    mixed = viewer.get(url).content.decode()
    assert 'class="source-share">&lt;0.1%</span>' in mixed
    assert 'class="source-share">&gt;99.9%</span>' in mixed
    assert 'class="source-share">0%</span>' in mixed
    assert 'class="source-pie-label chat"' not in mixed
    assert 'class="figure" data-countup="120"' in mixed


def test_unknown_or_unconsented_student_is_404(viewer):
    make_student("ghost", consented=False)
    assert viewer.get("/dashboard/students/ghost/").status_code == 404
    assert viewer.get("/dashboard/students/nobody/").status_code == 404


def test_pages_never_show_refs_or_tokens(viewer):
    asha = make_student("asha")
    add(asha, "chatgpt", ist(0, 9), 30, ref="secretref")
    for url in ["/dashboard/", "/dashboard/students/asha/"]:
        assert "secretref" not in viewer.get(url).content.decode()


def test_settings_root_redirects_to_first_settings_page(viewer):
    assert viewer.get("/dashboard/settings/").url == "/dashboard/settings/repos/"


@pytest.mark.parametrize("now, before, expected", [
    (90 * M, 30 * M, "+1 h 00 m"), (30 * M, 90 * M, "−1 h 00 m"), (30 * M, 30 * M, "same"),
    (20 * M, timedelta(), "new"), (timedelta(), timedelta(), "same"),
    (timedelta(seconds=20), timedelta(), "same"),
])
def test_change_filter(now, before, expected):
    from web.templatetags.tracker_format import change
    assert change(now, before) == expected
