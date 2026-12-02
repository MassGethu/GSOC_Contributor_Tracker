"""The mentor area (A2): every page here is mentors only; students get 403 (web/roles.py).

    mentor/                              who needs me this week + the cohort table  B1, B2
    mentor/students/<name>/              one student's file                         C1, C2, D1
    mentor/students/<name>/notes/add/    add a private mentor note                  D1
    mentor/notes/<id>/delete/            delete one (its author, or staff)          D1
    mentor/blockers/<id>/                mark a blocker handled, or reopen it       D3
    mentor/weekly-notes/<id>/reply/      reply to a weekly note                     D2
    mentor/weekly-notes/<id>/chat/       tick a shared chat as checked              C6

Lists show "My students" by default for a mentor with linked students (A3); a student's
file opens for any mentor.
"""
from django.contrib import messages
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_http_methods, require_POST

from tracker.models import MentorNote, Student, WeeklyNote

from . import dashboard, journey, mentor, notes, roles
from . import season as seasons
from .views import _documentation


@roles.mentor_required
@require_http_methods(["GET"])
def home(request):
    now = timezone.now()
    ids, show_all, has_mine = roles.scope(request)
    entries = mentor.cohort(now, ids)
    return render(request, "web/mentor.html", {
        "entries": entries,
        "queue": mentor.queue(entries),
        "new_docs": [(e, doc) for e in entries for doc in e.docs],
        "show_all": show_all, "has_mine": has_mine,
        "this_week": notes.monday(now),
        "weeks": mentor.week_bounds(now),
    })


def _consented(username: str) -> Student:
    student = (Student.objects.filter(github_username__iexact=username, consented_at__isnull=False)
               .first())
    if student is None:
        raise Http404("No such member")
    return student


@roles.mentor_required
@require_http_methods(["GET"])
def student_file(request, username):
    now = timezone.now()
    student = _consented(username)
    entry = mentor.cohort(now, {student.id})[0]
    row, _ = dashboard.member(student, now)
    history = list(student.notes.select_related("handled_by", "replied_by", "chat_checked_by"))
    context = {
        "entry": entry, "row": row, "group_labels": dashboard.GROUP_LABELS,
        "weeks": list(zip(mentor.week_bounds(now), entry.weeks)),
        "history": history, "repeats": mentor.repeats(history),
        "this_week": notes.monday(now),
        "mentor_notes": student.mentor_notes.select_related("author"),
        "mentor_note_limit": MentorNote.LIMIT,
    }
    context.update(_documentation(student, is_me=False))
    context["docs_by_pr"] = {}
    for doc in context["documents"]:
        context["docs_by_pr"].setdefault(doc.pull_request_id, []).append(doc)
    context.update(journey.context(student, now, seasons.current(now)))
    return render(request, "web/mentor_student.html", context)


def _back(request, fallback: str):
    target = request.POST.get("next", "")
    if url_has_allowed_host_and_scheme(target, {request.get_host()}, request.is_secure()):
        return redirect(target)
    return redirect(fallback)


@roles.mentor_required
@require_POST
def note_add(request, username):
    student = _consented(username)
    page = reverse("web:mentor-student", args=[student.github_username]) + "#mentor-notes"
    text = notes.clean(request.POST.get("text", ""))
    if not text:
        messages.error(request, "Write something first.")
    elif len(text) > MentorNote.LIMIT:
        messages.error(request, f"Keep it under {MentorNote.LIMIT} characters.")
    else:
        MentorNote.objects.create(student=student, author=request.user, text=text)
        messages.success(request, "Note saved. Only mentors can see it.")
    return redirect(page)


@roles.mentor_required
@require_POST
def note_delete(request, note_id):
    note = get_object_or_404(MentorNote.objects.select_related("student"), pk=note_id)
    if note.author_id != request.user.id and not request.user.is_staff:
        messages.error(request, "Only the mentor who wrote a note can delete it.")
    else:
        note.delete()
        messages.success(request, "Note deleted.")
    return redirect(reverse("web:mentor-student", args=[note.student.github_username])
                    + "#mentor-notes")


@roles.mentor_required
@require_POST
def blocker(request, note_id):
    """Mark a blocker handled (it leaves the queue), or reopen it. Records who and when."""
    note = get_object_or_404(WeeklyNote.objects.select_related("student"), pk=note_id,
                             student__consented_at__isnull=False)
    who = note.student.github_username
    if not note.blocked:
        raise Http404("No blocker on that note")
    if request.POST.get("action") == "reopen":
        note.handled_at, note.handled_by = None, None
        messages.success(request, f"{who}'s blocker is back in the queue.")
    else:
        note.handled_at, note.handled_by = timezone.now(), request.user
        messages.success(request, f"Marked {who}'s blocker handled.")
    # A queryset update, so a mentor's click doesn't bump the note's own updated_at.
    WeeklyNote.objects.filter(pk=note.pk).update(handled_at=note.handled_at,
                                                 handled_by=note.handled_by)
    return _back(request, reverse("web:mentor"))


def _weekly_note(note_id) -> WeeklyNote:
    return get_object_or_404(WeeklyNote.objects.select_related("student"), pk=note_id,
                             student__consented_at__isnull=False)


def _file(note: WeeklyNote) -> str:
    return reverse("web:mentor-student", args=[note.student.github_username]) + "#weekly-notes"


@roles.mentor_required
@require_POST
def reply(request, note_id):
    """D2: one short reply per weekly note, shown to the student under it. Saving replaces it;
    saving it empty removes it. With `handled` ticked (the default when the note has an open
    blocker) the blocker is marked handled too, as D3 would."""
    note = _weekly_note(note_id)
    text = notes.clean(request.POST.get("reply", ""))
    if len(text) > WeeklyNote.REPLY_LIMIT:
        messages.error(request, f"Keep the reply under {WeeklyNote.REPLY_LIMIT} characters.")
        return redirect(_file(note))
    now = timezone.now()
    fields = ({"reply": text, "replied_at": now, "replied_by": request.user} if text
              else {"reply": "", "replied_at": None, "replied_by": None})
    also_handled = bool(text and note.blocked and note.handled_at is None
                        and request.POST.get("handled") == "yes")
    if also_handled:
        fields.update(handled_at=now, handled_by=request.user)
    WeeklyNote.objects.filter(pk=note.pk).update(**fields)   # leaves the student's updated_at alone
    who = note.student.github_username
    if not text:
        messages.success(request, "Reply removed.")
    else:
        messages.success(request, f"Reply saved. {who} sees it under that week's note"
                                  + (", and the blocker is marked handled." if also_handled else "."))
    return redirect(_file(note))


@roles.mentor_required
@require_POST
def chat_checked(request, note_id):
    """C6: tick (or untick) that a mentor spot-checked the shared chat. Records who and when."""
    note = _weekly_note(note_id)
    if not note.chat_link:
        raise Http404("No chat link on that note")
    if request.POST.get("action") == "uncheck":
        WeeklyNote.objects.filter(pk=note.pk).update(chat_checked_at=None, chat_checked_by=None)
    else:
        WeeklyNote.objects.filter(pk=note.pk).update(chat_checked_at=timezone.now(),
                                                     chat_checked_by=request.user)
    return redirect(_file(note))
