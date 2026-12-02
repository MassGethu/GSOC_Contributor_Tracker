"""A member's journey, day one to now (J1, #41): the firsts that mark their GSoC season.

Built only from what we already store; no new data and no new queries per page beyond a
handful of aggregates:

    joined              Student.consented_at (accepted the privacy page)
    first <tool> data   earliest human interval per source group (editor / AI chat / agents)
    first PR, merge     PullRequest.created_at / merged_at on their registered repos
    first documentation Document.added_at
    season marks        the current season's start, milestones and end (Season, Milestone)

Every date is the IST calendar day (core.intervals.IST), like the rest of the dashboard.
Season marks still ahead of today are returned too, flagged `upcoming`, so the page can
show "what's next" after the "you are here" line.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime

from django.db.models import Min

from core.intervals import IST
from tracker.models import ActivityInterval, PullRequest, Season, Student

from .dashboard import GROUP_OF

# Same-day events keep a stable, readable order: joining before data, a PR before its merge.
ORDER = {"joined": 0, "season": 1, "editor": 2, "chat": 3, "agent": 4, "pr": 5, "merge": 6,
         "doc": 7, "milestone": 8, "season-end": 9}


FIRST_TITLES = {"editor": "First editor time", "chat": "First AI chat time",
                "agent": "First coding-agent session"}
FIRST_DETAILS = {"editor": "From Hackatime", "chat": "A tagged chat, from the browser extension",
                 "agent": "Counts only the times they wrote to the agent"}


@dataclass
class Event:
    on: date                 # IST day
    kind: str                # a key of ORDER; also the CSS hook on the page
    title: str
    detail: str = ""
    url: str = ""
    upcoming: bool = False

    @property
    def sort_key(self):
        return (self.on, ORDER[self.kind])


def _day(moment: datetime) -> date:
    return moment.astimezone(IST).date()


def events(student: Student, now: datetime, season: Season | None = None) -> list[Event]:
    """The student's journey in date order. Upcoming season marks come last, flagged."""
    today = _day(now)
    found: list[Event] = []

    if student.consented_at:
        found.append(Event(_day(student.consented_at), "joined", "Joined the tracker"))

    firsts = (ActivityInterval.objects.filter(student=student, kind="human")
              .values("source").annotate(first=Min("start")))
    by_group: dict[str, datetime] = {}
    for row in firsts:
        group = GROUP_OF.get(row["source"])
        if group and (group not in by_group or row["first"] < by_group[group]):
            by_group[group] = row["first"]
    for group, first in by_group.items():
        found.append(Event(_day(first), group, FIRST_TITLES[group], FIRST_DETAILS[group]))

    prs = PullRequest.objects.filter(repo__student=student).select_related("repo")
    first_pr = prs.order_by("created_at").first()
    if first_pr:
        found.append(Event(_day(first_pr.created_at), "pr", "First pull request",
                           f"{first_pr.repo}#{first_pr.number} · {first_pr.title}", first_pr.url))
    first_merge = prs.filter(merged_at__isnull=False).order_by("merged_at").first()
    if first_merge:
        found.append(Event(_day(first_merge.merged_at), "merge", "First merged pull request",
                           f"{first_merge.repo}#{first_merge.number} · {first_merge.title}",
                           first_merge.url))

    first_doc = student.documents.order_by("added_at").first()
    if first_doc:
        found.append(Event(_day(first_doc.added_at), "doc", "First documentation",
                           first_doc.title, first_doc.url))

    if season is not None:
        found.append(Event(season.starts_on, "season", f"{season.name} began",
                           upcoming=season.starts_on > today))
        for mark in season.milestones.all():
            found.append(Event(mark.on, "milestone", mark.name, upcoming=mark.on > today))
        found.append(Event(season.ends_on, "season-end", f"{season.name} ends",
                           upcoming=season.ends_on > today))

    found.sort(key=lambda e: e.sort_key)
    return [e for e in found if not e.upcoming] + [e for e in found if e.upcoming]


def context(student: Student, now: datetime, season: Season | None = None) -> dict:
    """What `_journey.html` needs: the past, what's next, and which day of theirs it is."""
    timeline = events(student, now, season)
    out = {"journey_past": [e for e in timeline if not e.upcoming],
           "journey_next": [e for e in timeline if e.upcoming]}
    if student.consented_at:
        out["journey_day"] = (_day(now) - _day(student.consented_at)).days + 1
    return out
