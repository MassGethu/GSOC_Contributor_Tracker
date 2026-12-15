"""PR documentation (D1, #39): add or remove a documentation link on your member page.

`document_add` answers a normal form POST with a redirect and a message. When the page's
script sends `Accept: application/json` it answers `{"redirect": ...}` or
`{"error": "<message for the student>"}` instead, so a mistake doesn't wipe the form.

Only the student adds or removes their own links. Everyone who can see the member page
(`views._can_view`) sees the links; the docs themselves are shared by link on Google.
"""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import Http404, JsonResponse
from django.shortcuts import redirect
from django.urls import reverse
from django.views.decorators.http import require_POST

from tracker.models import Document, PullRequest

from . import documents
from .views import _student


def _my_page(student) -> str:
    return reverse("web:member", args=[student.github_username]) + "#documentation"


def _wants_json(request) -> bool:
    return "application/json" in request.headers.get("Accept", "")


@login_required
@require_POST
def document_add(request):
    student = _student(request)
    if student is None or student.consented_at is None:
        raise Http404("No member profile")

    def refuse(message):
        if _wants_json(request):
            return JsonResponse({"error": message}, status=400)
        messages.error(request, message)
        return redirect(_my_page(student))

    title = " ".join(request.POST.get("title", "").split())[:120]
    if not title:
        return refuse("Give the document a title.")
    pr = None
    if request.POST.get("pr"):
        pr = PullRequest.objects.filter(pk=request.POST["pr"], repo__student=student).first()
        if pr is None:
            return refuse("That pull request isn't one of yours.")
    try:
        doc_id, drive_url = documents.parse_link(request.POST.get("link", ""))
        if not drive_url:
            documents.check_shared(doc_id)
    except documents.InvalidLink as exc:
        return refuse(str(exc))

    # One document per PR: adding another link for the same PR replaces the old one.
    with transaction.atomic():
        replaced = False
        if pr is not None:
            # Serialize submissions for this PR so two requests cannot both replace its link.
            pr = PullRequest.objects.select_for_update().filter(pk=pr.pk).first()
            if pr is None:
                return refuse("That pull request isn't one of yours.")
            deleted, _ = Document.objects.filter(student=student, pull_request=pr).delete()
            replaced = bool(deleted)
        Document.objects.create(student=student, pull_request=pr, title=title, google_id=doc_id,
                                drive_url=drive_url)
    messages.success(request, f"Added “{title}”." + (" It replaces the previous link." if replaced else ""))
    if _wants_json(request):
        return JsonResponse({"redirect": _my_page(student)})
    return redirect(_my_page(student))


@login_required
@require_POST
def document_delete(request, doc_id):
    student = _student(request)
    document = Document.objects.filter(pk=doc_id, student=student).first()
    if student is None or document is None:
        raise Http404("No such document")
    document.delete()
    messages.success(request, f"Removed “{document.title}”. You can still open the original item in Google.")
    return redirect(_my_page(student))
