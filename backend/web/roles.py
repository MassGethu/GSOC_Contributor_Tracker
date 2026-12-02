"""Who is a mentor (A1), the mentor-only guard (A2), and whose students they see (A3).

A mentor is either
    - a staff account (faculty, admins), or
    - a GitHub account listed in admin under Mentors (tracker.Mentor).

Sign-in stays GitHub: every GitHub sign-in gets a Student row (web/adapters.py), so a
signed-in user's GitHub login is their Student.github_username. A mentor doesn't have to
accept the student privacy page to open the mentor area; nothing of theirs is tracked
unless they also register a repo and install a client.
"""
from __future__ import annotations

from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied

from tracker.models import Mentor, Student

_CACHE = "_mentor_row"


def mentor_row(user) -> Mentor | None:
    """The user's Mentor row, if any (cached on the user for the request)."""
    if not getattr(user, "is_authenticated", False):
        return None
    if not hasattr(user, _CACHE):
        login = (Student.objects.filter(user=user).values_list("github_username", flat=True)
                 .first())
        row = Mentor.objects.filter(github_username__iexact=login).first() if login else None
        setattr(user, _CACHE, row)
    return getattr(user, _CACHE)


def is_mentor(user) -> bool:
    if not getattr(user, "is_authenticated", False):
        return False
    return user.is_staff or mentor_row(user) is not None


def mentor_required(view):
    """Sign in first; then 403 for anyone who isn't a mentor (students included)."""
    @login_required
    @wraps(view)
    def guarded(request, *args, **kwargs):
        if not is_mentor(request.user):
            raise PermissionDenied("Mentors only")
        return view(request, *args, **kwargs)
    return guarded


def scope(request) -> tuple[set[int] | None, bool, bool]:
    """Which students this mentor's pages show: (ids or None for everyone, showing all?,
    has a "My students" list at all?). Default is "My students"; `?all=1` shows everyone.
    A mentor with nobody linked (and staff without a Mentor row) always sees everyone."""
    row = mentor_row(request.user)
    mine = set(row.students.values_list("id", flat=True)) if row else set()
    if not mine:
        return None, True, False
    show_all = request.GET.get("all") == "1"
    return (None if show_all else mine), show_all, True


def context(request) -> dict:
    """Template context processor: `is_mentor` for the nav."""
    return {"is_mentor": is_mentor(getattr(request, "user", None))}
