"""Mentor view (M1, #51): one page answering "who needs a look from me this week?".

Mentors only (A2, web/roles.py): students get 403. A mentor with linked students sees
"My students" by default and can switch to everyone (A3).
"""
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.http import require_http_methods

from . import mentor, notes, roles


@roles.mentor_required
@require_http_methods(["GET"])
def mentor_view(request):
    ids, show_all, has_mine = roles.scope(request)
    everyone, dates, _ = mentor.looks(timezone.now(), ids)
    flagged = [look for look in everyone if look.flagged]
    return render(request, "web/mentor.html", {
        "flagged": flagged,
        "calm": [look for look in everyone if not look.flagged],
        "dates": dates,
        "show_all": show_all, "has_mine": has_mine,
        "blocked_count": sum(bool(look.blocker) for look in everyone),
        "this_week": notes.monday(timezone.now()),
        "quiet_count": sum(look.quiet for look in everyone),
        "doc_count": sum(len(look.docs) for look in everyone),
        "opened_count": sum(len(look.opened) for look in everyone),
        "merged_count": sum(len(look.merged) for look in everyone),
        "member_count": len(everyone),
    })
