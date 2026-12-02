"""Weekly notes (J4, #44): each week a student writes what they did and what blocked them.

A week is Monday to Sunday in IST, like the rest of the dashboard. Only the current week's
note can be written or changed, so earlier weeks stay as they were written. Notes are shown
on the member page to everyone who can see it; deleting your data deletes them (they
cascade with the Student).
"""
from __future__ import annotations

from datetime import date, datetime, timedelta

from core.intervals import IST
from tracker.models import Student, WeeklyNote


def monday(now: datetime) -> date:
    today = now.astimezone(IST).date()
    return today - timedelta(days=today.weekday())


def clean(text: str) -> str:
    """Trim, normalise line endings, and keep at most one blank line between paragraphs."""
    lines = [line.rstrip() for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    out: list[str] = []
    for line in lines:
        if line or (out and out[-1]):
            out.append(line)
    return "\n".join(out).strip()


def note_context(student: Student, now: datetime, is_me: bool) -> dict:
    """The member page's Weekly notes card."""
    week = monday(now)
    notes = list(student.notes.select_related("replied_by"))
    mine = next((n for n in notes if n.week_of == week), None)
    return {
        "notes": [n for n in notes if not (is_me and n.week_of == week)],
        "this_week": week, "this_week_end": week + timedelta(days=6),
        "this_week_note": mine, "note_limit": WeeklyNote.LIMIT,
    }
