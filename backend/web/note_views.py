"""Weekly notes (J4, #44): write or change this week's note on your member page.

There's no way to name a week: the view always writes the current IST week, so past notes
are read-only by construction. Sending every field empty removes this week's note.

C6: `chat_link` is optional, an http(s) link to one tagged chat for a mentor spot-check. We
store the link only and never open it; changing it clears a mentor's "checked".
"""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.core.validators import URLValidator
from django.http import Http404
from django.shortcuts import redirect
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from tracker.models import WeeklyNote

from . import notes
from .views import _student


@login_required
@require_POST
def note_save(request):
    student = _student(request)
    if student is None or student.consented_at is None:
        raise Http404("No member profile")
    page = reverse("web:member", args=[student.github_username]) + "#notes"
    did = notes.clean(request.POST.get("did", ""))
    blocked = notes.clean(request.POST.get("blocked", ""))
    chat_link = request.POST.get("chat_link", "").strip()
    if len(did) > WeeklyNote.LIMIT or len(blocked) > WeeklyNote.LIMIT:
        messages.error(request, f"Keep each part under {WeeklyNote.LIMIT} characters.")
        return redirect(page)
    if chat_link:
        try:
            URLValidator(schemes=["http", "https"])(chat_link)
            if len(chat_link) > 500:
                raise ValidationError("too long")
        except ValidationError:
            messages.error(request, "The chat link must be a web address starting with https://. "
                                    "Leave it empty if you don't want to share one.")
            return redirect(page)

    week = notes.monday(timezone.now())
    if not did and not blocked and not chat_link:
        removed, _ = WeeklyNote.objects.filter(student=student, week_of=week).delete()
        if removed:
            messages.success(request, "Removed this week's note.")
        else:
            messages.error(request, "Write what you did, what blocked you, or both.")
        return redirect(page)

    fields = {"did": did, "blocked": blocked, "chat_link": chat_link}
    before = WeeklyNote.objects.filter(student=student, week_of=week).first()
    if before is not None and before.blocked != blocked:
        fields.update(handled_at=None, handled_by=None)    # a new blocker needs a new look (D3)
    if before is not None and before.chat_link != chat_link:
        fields.update(chat_checked_at=None, chat_checked_by=None)   # a new chat to check (C6)
    _, created = WeeklyNote.objects.update_or_create(student=student, week_of=week,
                                                     defaults=fields)
    messages.success(request, "Saved this week's note." if created else "Updated this week's note.")
    return redirect(page)
