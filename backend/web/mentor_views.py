"""Mentor view (M1, #51): one page answering "who needs a look from me this week?".

Same access as the other dashboard pages (views._can_view) until open question 2 (who may
see named data) is decided.
"""
from django.contrib.auth.decorators import login_required
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.http import require_http_methods

from . import mentor, notes
from .views import _can_view


@login_required
@require_http_methods(["GET"])
def mentor_view(request):
    if (denied := _can_view(request)) is not None:
        return denied
    everyone, dates, _ = mentor.looks(timezone.now())
    flagged = [look for look in everyone if look.flagged]
    return render(request, "web/mentor.html", {
        "flagged": flagged,
        "calm": [look for look in everyone if not look.flagged],
        "dates": dates,
        "blocked_count": sum(bool(look.blocker) for look in everyone),
        "this_week": notes.monday(timezone.now()),
        "quiet_count": sum(look.quiet for look in everyone),
        "doc_count": sum(len(look.docs) for look in everyone),
        "opened_count": sum(len(look.opened) for look in everyone),
        "merged_count": sum(len(look.merged) for look in everyone),
        "member_count": len(everyone),
    })
