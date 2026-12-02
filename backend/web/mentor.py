"""Mentor view (M1, #51): who needs a look this week.

For each consented member, over the last 7 IST days (the dashboard's window):

    quiet        no human activity for 7 days or more, or none ever
    new docs     documentation linked in the window, with its AI summary (D2)
    PRs          opened or merged in the window
    blocker      "what blocked me" from this week's note, or last week's if this week has
                 none yet (J4), so Monday morning still shows last week's open blockers

Members with something to flag come first, alphabetically; everyone else is listed after
them in one line. Never ranked by hours; no hours on this page at all.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta

from django.db.models import Max

from tracker.models import ActivityInterval, Document, Student, WeeklyNote

from .dashboard import window
from .notes import monday

QUIET = timedelta(days=7)


@dataclass
class Look:
    student: Student
    repos: list
    last_active: datetime | None = None
    quiet: bool = False
    docs: list = field(default_factory=list)
    opened: list = field(default_factory=list)
    merged: list = field(default_factory=list)
    blocker: WeeklyNote | None = None

    @property
    def prs(self) -> list:
        """Opened or merged this week, each once, newest activity first."""
        seen = {pr.pk: pr for pr in self.opened + self.merged}
        return sorted(seen.values(), key=lambda pr: pr.merged_at or pr.created_at, reverse=True)

    @property
    def flagged(self) -> bool:
        return bool(self.blocker or self.quiet or self.docs or self.opened or self.merged)


def looks(now: datetime, ids: set[int] | None = None) -> tuple[list[Look], list, datetime]:
    """(every member's Look, alphabetical; the window's dates; its start). `ids` narrows it
    to one mentor's students (web/roles.scope); None is everyone."""
    dates, start, _ = window(now)
    members = Student.objects.filter(consented_at__isnull=False)
    if ids is not None:
        members = members.filter(id__in=ids)
    students = list(members.prefetch_related("repos__pull_requests").order_by("github_username"))
    ids = [s.id for s in students]
    last = dict(ActivityInterval.objects.filter(student_id__in=ids, kind="human")
                .values("student_id").annotate(last=Max("end"))
                .values_list("student_id", "last"))
    docs: dict = {sid: [] for sid in ids}
    for doc in (Document.objects.filter(student_id__in=ids, added_at__gte=start)
                .select_related("pull_request__repo")):
        docs[doc.student_id].append(doc)

    this_week = monday(now)
    blockers: dict = {}
    for note in (WeeklyNote.objects.filter(student_id__in=ids, week_of__gte=this_week - timedelta(days=7))
                 .order_by("week_of")):                      # this week's wins over last week's
        if note.week_of == this_week:
            blockers[note.student_id] = note if note.blocked else None
        elif note.blocked and note.student_id not in blockers:
            blockers[note.student_id] = note

    out = []
    for student in students:
        look = Look(student=student, repos=list(student.repos.all()),
                    last_active=last.get(student.id), docs=docs[student.id],
                    blocker=blockers.get(student.id))
        look.quiet = look.last_active is None or now - look.last_active >= QUIET
        prs = [pr for repo in look.repos for pr in repo.pull_requests.all()]
        look.opened = sorted((pr for pr in prs if pr.created_at >= start),
                             key=lambda pr: pr.created_at, reverse=True)
        look.merged = sorted((pr for pr in prs if pr.merged_at and pr.merged_at >= start),
                             key=lambda pr: pr.merged_at, reverse=True)
        out.append(look)
    out.sort(key=lambda look: look.student.github_username.lower())
    return out, dates, start
