"""The mentor dashboard (B1, B2, C2): who needs a mentor this week, and the whole cohort.

Built only from data we already store. Nobody types anything new for it:

    blocked      "what blocked me" from this week's note, else last week's (J4), unless a
                 mentor marked it handled (D3). "Blocked again" when it echoes an earlier week.
    quiet        no human activity for 7 days or more, or none ever
    dropping     the last 7 days under half their own usual week (the median of the three
                 weeks before), when their usual week is at least 2 h. Only ever compared with
                 themselves, never with anyone else.
    no PR        no pull request opened in the last 3 weeks, once they've been here that long

The queue is ranked by how much attention a student needs (blocked, then quiet, then
dropping, then no PR), never by hours; ties are alphabetical. The cohort table is
alphabetical. A "week" here is 7 IST days ending today, the same window as the members
table, so Monday mornings don't read as a drop.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, time, timedelta
from statistics import median

from django.db.models import Max

from core.intervals import IST, union
from tracker.models import ActivityInterval, Document, Student, WeeklyNote

from .notes import monday

WEEKS = 6                              # weeks of trend on the table and the student file
QUIET = timedelta(days=7)
DROP_FLOOR = timedelta(hours=2)        # a usual week under this is too small to call a drop
DROP_RATIO = 0.5
NO_PR = timedelta(weeks=3)

# Rank: the heavier reason first. A student with several reasons adds them up.
WEIGHTS = {"blocked": 8, "quiet": 4, "dropping": 2, "no_pr": 1}


@dataclass
class Reason:
    kind: str          # a key of WEIGHTS; also the CSS hook
    label: str
    detail: str = ""


@dataclass
class Entry:
    student: Student
    repos: list
    weeks: list = field(default_factory=list)    # WEEKS totals, oldest first; last = last 7 days
    last_active: datetime | None = None
    blocker: WeeklyNote | None = None            # the open blocker the queue shows
    blocked_again: bool = False
    this_note: WeeklyNote | None = None          # this week's note, if any
    docs: list = field(default_factory=list)     # documentation added in the last 7 days
    reasons: list = field(default_factory=list)

    @property
    def this_week(self) -> timedelta:
        return self.weeks[-1]

    @property
    def last_week(self) -> timedelta:
        return self.weeks[-2]

    @property
    def usual(self) -> timedelta:
        """Their own usual week: the median of the three weeks before the last 7 days."""
        return median(self.weeks[-4:-1])

    @property
    def peak(self) -> timedelta:
        return max(self.weeks)

    @property
    def trend(self) -> str:
        """up / down / flat against the 7 days before, or 'new' from nothing."""
        now, before = self.this_week, self.last_week
        if not before:
            return "new" if now >= timedelta(minutes=30) else "flat"
        ratio = now / before
        return "up" if ratio >= 1.25 else "down" if ratio <= 0.75 else "flat"

    @property
    def prs(self) -> list:
        return sorted((pr for repo in self.repos for pr in repo.pull_requests.all()),
                      key=lambda pr: pr.created_at, reverse=True)

    @property
    def open_prs(self) -> int:
        return sum(pr.state == "open" for pr in self.prs)

    @property
    def merged_prs(self) -> int:
        return sum(pr.state == "merged" for pr in self.prs)

    @property
    def note_status(self) -> str:
        """This week's note: none / written / blocked / handled."""
        note = self.this_note
        if note is None:
            return "none"
        if note.blocked:
            return "handled" if note.handled_at else "blocked"
        return "written"

    @property
    def score(self) -> int:
        return sum(WEIGHTS[r.kind] for r in self.reasons) + (1 if self.blocked_again else 0)


# --- Weekly totals -----------------------------------------------------------------------

def week_bounds(now: datetime, weeks: int = WEEKS) -> list[tuple[datetime, datetime]]:
    """`weeks` windows of 7 IST days, oldest first. The newest ends now and starts at
    midnight IST six days ago (the members table's window); each earlier one is the 7
    days before it."""
    today = now.astimezone(IST).date()
    first = datetime.combine(today - timedelta(days=6), time.min, tzinfo=IST)
    out = []
    for k in range(weeks - 1, -1, -1):
        start = first - timedelta(days=7 * k)
        out.append((start, now if k == 0 else start + timedelta(days=7)))
    return out


def weekly_totals(intervals, bounds) -> list[timedelta]:
    """Deduplicated effort per window: the union of human intervals, clipped to it."""
    out = []
    for start, end in bounds:
        clipped = [(max(s, start), min(e, end)) for s, e in intervals if s < end and e > start]
        out.append(sum((e - s for s, e in union(clipped)), timedelta()))
    return out


def _intervals(ids, since: datetime, until: datetime) -> dict:
    out: dict = {sid: [] for sid in ids}
    for sid, s, e in (ActivityInterval.objects
                      .filter(student_id__in=ids, kind="human", end__gt=since, start__lt=until)
                      .values_list("student_id", "start", "end")):
        out[sid].append((s, e))
    return out


# --- Repeating blockers (C2) --------------------------------------------------------------

STOP = set("""about after again also and any are because been before being but can cant
could did didnt does doesnt dont each even from get getting got had has have how into its
just know like more most much need needs not now only other out over some still than that
the their them then there these they this those too trying very want was wasnt way week
were what when where which while will with without wont work working would yet your""".split())
SUFFIXES = ("ing", "ed", "ly", "es", "s", "e")


def keywords(text: str) -> set[str]:
    """The words that carry a blocker's meaning, lightly stemmed: 'fixtures fail' and
    'failing fixture' share both."""
    out = set()
    for word in re.findall(r"[a-z0-9]+", text.lower().replace("'", "")):
        if len(word) < 4 or word in STOP:
            continue
        for suffix in SUFFIXES:
            if word.endswith(suffix) and len(word) - len(suffix) >= 4:
                word = word[: -len(suffix)]
                break
        out.add(word)
    return out


def echoes(earlier: str, later: str) -> bool:
    """Do two blockers look like the same problem? Two shared keywords, or every keyword
    of a short one."""
    a, b = keywords(earlier), keywords(later)
    shared = a & b
    return len(shared) >= 2 or bool(shared and shared == min(a, b, key=len))


def repeats(notes) -> dict[int, WeeklyNote]:
    """{note id: the earliest earlier note whose blocker it echoes}, for one student."""
    blocked = sorted((n for n in notes if n.blocked), key=lambda n: n.week_of)
    out = {}
    for i, note in enumerate(blocked):
        earlier = next((e for e in blocked[:i] if echoes(e.blocked, note.blocked)), None)
        if earlier:
            out[note.id] = earlier
    return out


# --- The cohort ---------------------------------------------------------------------------

def _reasons(entry: Entry, now: datetime) -> list[Reason]:
    out = []
    if entry.blocker:
        when = "this week" if entry.blocker.week_of == monday(now) else "last week"
        out.append(Reason("blocked", "Blocked again" if entry.blocked_again else "Blocked", when))
    quiet = entry.last_active is None or now - entry.last_active >= QUIET
    if quiet:
        out.append(Reason("quiet", "No activity yet" if entry.last_active is None else
                          f"Quiet {(now - entry.last_active).days} days"))
    elif entry.usual >= DROP_FLOOR and entry.this_week < entry.usual * DROP_RATIO:
        out.append(Reason("dropping", "Effort down", "against their usual week"))
    joined = entry.student.consented_at
    if joined and now - joined >= NO_PR:
        latest = max((pr.created_at for pr in entry.prs), default=None)
        if latest is None or now - latest >= NO_PR:
            out.append(Reason("no_pr", f"No PR in {NO_PR.days // 7} weeks"))
    return out


def cohort(now: datetime, ids: set[int] | None = None) -> list[Entry]:
    """One Entry per consented student (or just `ids`), alphabetical."""
    members = Student.objects.filter(consented_at__isnull=False)
    if ids is not None:
        members = members.filter(id__in=ids)
    students = list(members.prefetch_related("repos__pull_requests"))
    sids = [s.id for s in students]
    bounds = week_bounds(now)
    by_student = _intervals(sids, bounds[0][0], now)
    last = dict(ActivityInterval.objects.filter(student_id__in=sids, kind="human")
                .values("student_id").annotate(last=Max("end"))
                .values_list("student_id", "last"))

    this_week = monday(now)
    notes: dict = {sid: [] for sid in sids}
    for note in WeeklyNote.objects.filter(student_id__in=sids).order_by("week_of"):
        notes[note.student_id].append(note)
    docs: dict = {sid: [] for sid in sids}
    for doc in (Document.objects.filter(student_id__in=sids, added_at__gte=bounds[-1][0])
                .select_related("pull_request__repo")):
        docs[doc.student_id].append(doc)

    out = []
    for student in students:
        mine = notes[student.id]
        entry = Entry(student=student, repos=list(student.repos.all()),
                      weeks=weekly_totals(by_student[student.id], bounds),
                      last_active=last.get(student.id), docs=docs[student.id])
        current = next((n for n in mine if n.week_of == this_week), None)
        previous = next((n for n in mine if n.week_of == this_week - timedelta(days=7)), None)
        entry.this_note = current
        # This week's note decides; with none yet, last week's blocker still stands.
        candidate = current if current is not None else previous
        if candidate is not None and candidate.blocked and candidate.handled_at is None:
            entry.blocker = candidate
            entry.blocked_again = candidate.id in repeats(mine)
        entry.reasons = _reasons(entry, now)
        out.append(entry)
    out.sort(key=lambda e: e.student.github_username.lower())
    return out


def queue(entries: list[Entry]) -> list[Entry]:
    """Those who need a look, most first; ties alphabetical (entries already are)."""
    return sorted((e for e in entries if e.reasons), key=lambda e: -e.score)
