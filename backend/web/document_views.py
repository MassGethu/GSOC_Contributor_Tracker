"""PR documentation pages (D1, #39): upload, open and delete a student's PDFs.

The upload is three requests from `static/web/documents.js` (see web/documents.py):
`document_new` → PUT to the signed URL → `document_confirm`. The JSON endpoints answer
`{"error": "..."}` with a message meant for the student.

Who may do what:
- upload, replace, delete: only the student, on their own PRs;
- open: anyone allowed to see the dashboard (`views._can_view`), as decided for D1.
"""
import logging

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core import signing
from django.db import transaction
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import redirect
from django.urls import reverse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from tracker.models import Document, PullRequest

from . import documents
from .views import _can_view, _student

log = logging.getLogger(__name__)

NOT_SET_UP = "Uploading documentation isn't set up on this server yet. Tell the maintainer."
STORAGE_DOWN = "The file store didn't answer. Nothing was saved; try again in a minute."


def _error(message: str, status: int = 400) -> JsonResponse:
    return JsonResponse({"error": message}, status=status)


def _my_page(student) -> str:
    return reverse("web:member", args=[student.github_username]) + "#documentation"


def _own_document(request, doc_id: int, status: str) -> Document:
    student = _student(request)
    document = Document.objects.filter(pk=doc_id, student=student, status=status).first()
    if student is None or document is None:
        raise Http404("No such document")
    return document


@login_required
@require_POST
def document_new(request):
    """Reserve a storage key for one upload and return where the browser should PUT it."""
    student = _student(request)
    if student is None or student.consented_at is None:
        return _error("Only members who accepted the privacy page can upload.", 403)
    store = documents.storage()
    if store is None:
        return _error(NOT_SET_UP, 503)

    title = " ".join(request.POST.get("title", "").split())[:120]
    if not title:
        return _error("Give the document a title.")
    try:
        size = int(request.POST.get("size", ""))
    except ValueError:
        return _error("Choose a PDF to upload.")
    if size <= 0:
        return _error("That file is empty.")
    if size > settings.DOCS_MAX_BYTES:
        return _error(f"The file is bigger than {settings.DOCS_MAX_BYTES // 2**20} MB. "
                      "Compress the images in it, or split it into two documents.")
    pr = None
    if request.POST.get("pr"):
        pr = PullRequest.objects.filter(pk=request.POST["pr"], repo__student=student).first()
        if pr is None:
            return _error("That pull request isn't one of yours.")

    document = Document.objects.create(student=student, pull_request=pr, title=title,
                                       key=documents.new_key(student), size=size)
    try:
        target = store.upload_target(document)
    except documents.StorageError as exc:
        log.warning("document upload slot failed: %s", exc)
        document.delete()
        return _error(STORAGE_DOWN, 502)
    return JsonResponse({
        "upload": {"url": target.url, "method": target.method, "headers": target.headers},
        "confirm": reverse("web:document-confirm", args=[document.pk]),
    })


@csrf_exempt            # the signed token in the URL is the credential, like Supabase's
@login_required
@require_http_methods(["PUT"])
def document_local_upload(request, doc_id):
    """Local development only: stands in for Supabase's signed upload URL."""
    store = documents.storage()
    if not isinstance(store, documents.LocalStorage):
        raise Http404
    try:
        claim = signing.loads(request.GET.get("token", ""), salt=documents.UPLOAD_SALT,
                              max_age=documents.UPLOAD_MAX_AGE)
    except signing.BadSignature:
        return HttpResponse("Upload link expired; start again.", status=403)
    document = _own_document(request, doc_id, Document.PENDING)
    if claim != {"id": document.pk, "key": document.key}:
        return HttpResponse("Upload link doesn't match.", status=403)
    # read() rather than .body: .body refuses anything over DATA_UPLOAD_MAX_MEMORY_SIZE.
    store.save(document.key, request.read(settings.DOCS_MAX_BYTES + 1))
    return HttpResponse(status=200)


@login_required
@require_POST
def document_confirm(request, doc_id):
    """Check what actually arrived in storage, then make the document visible."""
    document = _own_document(request, doc_id, Document.PENDING)
    store = documents.storage()
    if store is None:
        return _error(NOT_SET_UP, 503)
    try:
        data = store.read(document.key)
        if data is None:
            document.delete()
            return _error("The upload didn't arrive. Try again.")
        try:
            pages = documents.inspect_pdf(data)
        except documents.InvalidDocument as exc:
            store.delete([document.key])
            document.delete()
            return _error(str(exc))

        # One document per PR: a new upload for the same PR replaces the old one.
        replaced = []
        if document.pull_request_id:
            replaced = list(Document.objects.filter(
                student=document.student, pull_request=document.pull_request_id,
                status=Document.READY).exclude(pk=document.pk))
        store.delete([old.key for old in replaced])
    except documents.StorageError as exc:
        log.warning("document confirm failed: %s", exc)
        return _error(STORAGE_DOWN, 502)

    with transaction.atomic():
        Document.objects.filter(pk__in=[old.pk for old in replaced]).delete()
        document.size, document.pages, document.status = len(data), pages, Document.READY
        document.save(update_fields=["size", "pages", "status"])
    messages.success(request, f"“{document.title}” uploaded ({pages} page{'s' * (pages != 1)})."
                     + (" It replaces the previous version." if replaced else ""))
    return JsonResponse({"redirect": _my_page(document.student)})


@login_required
@require_GET
def document_file(request, doc_id):
    """Open a PDF: permission check here, then a short-lived link to the file."""
    if (denied := _can_view(request)) is not None:
        return denied
    document = (Document.objects.select_related("student")
                .filter(pk=doc_id, status=Document.READY, student__consented_at__isnull=False)
                .first())
    store = documents.storage()
    if document is None or store is None:
        raise Http404("No such document")
    try:
        return store.open_response(document)
    except (documents.StorageError, FileNotFoundError) as exc:
        log.warning("document open failed: %s", exc)
        messages.error(request, "That document can't be opened right now. Try again in a minute.")
        return redirect(reverse("web:member", args=[document.student.github_username]))


@login_required
@require_POST
def document_delete(request, doc_id):
    document = _own_document(request, doc_id, Document.READY)
    store = documents.storage()
    try:
        if store is not None:
            store.delete([document.key])
    except documents.StorageError as exc:
        log.warning("document delete failed: %s", exc)
        messages.error(request, "The file store didn't answer, so nothing was deleted. "
                       "Try again in a minute.")
        return redirect(_my_page(document.student))
    document.delete()
    messages.success(request, f"Deleted “{document.title}”.")
    return redirect(_my_page(document.student))
