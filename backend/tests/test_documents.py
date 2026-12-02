"""D1 (#39): PR documentation PDFs: checks, the three-step upload, who may open and
delete them, and Delete my data. Uses LocalStorage in a temp folder; the Supabase
backend is tested against a faked `requests`, never the network."""
import io
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from django.contrib.auth import get_user_model
from pypdf import PdfWriter

from tracker.models import Document, PullRequest, Student, TrackedRepo
from web import documents

pytestmark = pytest.mark.django_db
NEW, DELETE_ME = "/dashboard/documents/new/", "/dashboard/settings/delete/"
WHEN = datetime(2026, 11, 20, tzinfo=UTC)


def pdf(pages=2, password=None) -> bytes:
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=200, height=200)
    if password:
        writer.encrypt(password)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def make_student(username, consented=True):
    user = get_user_model().objects.create_user(username=username)
    student = Student.objects.create(user=user, github_username=username,
                                     consented_at=WHEN if consented else None)
    repo = TrackedRepo.objects.create(student=student, full_name=f"org/{username}",
                                      hackatime_project=username)
    PullRequest.objects.create(repo=repo, number=7, title=f"Fix {username}'s bug",
                               url=f"https://github.com/org/{username}/pull/7", state="open",
                               created_at=WHEN)
    return student


@pytest.fixture(autouse=True)
def local_storage(settings, tmp_path):
    settings.SUPABASE_URL = ""
    settings.DOCS_LOCAL_STORAGE = True
    settings.MEDIA_ROOT = tmp_path
    return tmp_path


@pytest.fixture
def asha(client):
    student = make_student("asha")
    client.force_login(student.user)
    return student


def stored(tmp_path) -> list[Path]:
    return [p for p in (tmp_path / "docs").rglob("*.pdf")] if (tmp_path / "docs").exists() else []


def upload(client, student, data: bytes, title="My PR notes", pr="mine"):
    """The browser's three steps. Returns the confirm response."""
    if pr == "mine":
        pr = PullRequest.objects.get(repo__student=student).pk
    slot = client.post(NEW, {"title": title, "pr": pr or "", "size": len(data)})
    assert slot.status_code == 200, slot.json()
    target = slot.json()["upload"]
    put = client.generic("PUT", target["url"], data, content_type="application/pdf")
    assert put.status_code == 200
    return client.post(slot.json()["confirm"])


# --- The checks -----------------------------------------------------------------------

def test_inspect_pdf_counts_pages():
    assert documents.inspect_pdf(pdf(3)) == 3


@pytest.mark.parametrize("data, says", [
    (b"PK\x03\x04 a word file", "isn't a PDF"),
    (b"%PDF-1.7 then garbage", "damaged"),
    (pdf(1, password="secret"), "password-protected"),
])
def test_inspect_pdf_refuses(data, says):
    with pytest.raises(documents.InvalidDocument, match=says):
        documents.inspect_pdf(data)


def test_inspect_pdf_refuses_big_files(settings):
    settings.DOCS_MAX_BYTES = 100
    with pytest.raises(documents.InvalidDocument, match="bigger than"):
        documents.inspect_pdf(pdf(1))


# --- Upload ---------------------------------------------------------------------------

def test_upload_end_to_end(client, asha, local_storage):
    response = upload(client, asha, pdf(4))
    assert response.status_code == 200
    assert response.json()["redirect"] == "/dashboard/students/asha/#documentation"
    doc = Document.objects.get()
    assert (doc.status, doc.pages, doc.title) == ("ready", 4, "My PR notes")
    assert doc.key.startswith(f"{asha.pk}/") and len(stored(local_storage)) == 1

    html = client.get("/dashboard/students/asha/").content.decode()
    assert "My PR notes" in html and "Documented" in html and "4 pages" in html
    assert "Needs `documents`" not in html                   # template comment never leaks


def test_general_document_has_no_pr(client, asha):
    upload(client, asha, pdf(1), title="Week 3 report", pr=None)
    assert Document.objects.get().pull_request is None
    assert "General document" in client.get("/dashboard/students/asha/").content.decode()


def test_new_upload_for_same_pr_replaces_the_old_one(client, asha, local_storage):
    upload(client, asha, pdf(1), title="First draft")
    upload(client, asha, pdf(2), title="Final")
    assert list(Document.objects.values_list("title", flat=True)) == ["Final"]
    assert len(stored(local_storage)) == 1


def test_not_a_pdf_is_deleted_after_the_check(client, asha, local_storage):
    response = upload(client, asha, b"PK\x03\x04 not a pdf")
    assert response.status_code == 400 and "isn't a PDF" in response.json()["error"]
    assert not Document.objects.exists() and stored(local_storage) == []


@pytest.mark.parametrize("fields, says", [
    ({"title": "", "size": 10}, "title"),
    ({"title": "x", "size": 0}, "empty"),
    ({"title": "x", "size": 11 * 2**20}, "bigger than 10 MB"),
    ({"title": "x"}, "Choose a PDF"),
])
def test_new_rejects_bad_fields(client, asha, fields, says):
    response = client.post(NEW, fields)
    assert response.status_code == 400 and says in response.json()["error"]
    assert not Document.objects.exists()


def test_cannot_attach_to_someone_elses_pr(client, asha):
    other = make_student("bilal")
    pr = PullRequest.objects.get(repo__student=other)
    response = client.post(NEW, {"title": "x", "size": 10, "pr": pr.pk})
    assert response.status_code == 400 and "isn't one of yours" in response.json()["error"]


def test_upload_needs_consent(client):
    student = make_student("chen", consented=False)
    client.force_login(student.user)
    assert client.post(NEW, {"title": "x", "size": 10}).status_code == 403


def test_upload_says_when_storage_is_not_set_up(client, asha, settings):
    settings.DOCS_LOCAL_STORAGE = False
    response = client.post(NEW, {"title": "x", "size": 10})
    assert response.status_code == 503 and "isn't set up" in response.json()["error"]
    assert "isn't set up on this server" in client.get("/dashboard/students/asha/").content.decode()


def test_local_upload_needs_the_signed_token(client, asha):
    slot = client.post(NEW, {"title": "x", "size": 10}).json()
    url = urlsplit(slot["upload"]["url"]).path
    assert client.generic("PUT", url + "?token=forged", b"%PDF-").status_code == 403


def test_cannot_confirm_someone_elses_upload(client, asha):
    slot = client.post(NEW, {"title": "x", "size": 10}).json()
    other = make_student("bilal")
    client.force_login(other.user)
    assert client.post(slot["confirm"]).status_code == 404


# --- Open and delete ------------------------------------------------------------------

def test_other_members_can_open_a_document(client, asha):
    upload(client, asha, pdf(1))
    doc = Document.objects.get()
    reader = make_student("bilal")
    client.force_login(reader.user)
    response = client.get(f"/dashboard/documents/{doc.pk}/")
    assert response.status_code == 200 and response["Content-Type"] == "application/pdf"
    assert b"".join(response.streaming_content).startswith(b"%PDF-")
    page = client.get("/dashboard/students/asha/").content.decode()
    assert "My PR notes" in page and "data-docs-upload" not in page and "Delete" not in page


def test_opening_needs_sign_in_and_consent(client, asha):
    upload(client, asha, pdf(1))
    url = f"/dashboard/documents/{Document.objects.get().pk}/"
    client.logout()
    assert client.get(url).status_code == 302                          # to sign in
    client.force_login(make_student("chen", consented=False).user)
    assert client.get(url).url == "/dashboard/privacy/"


def test_pending_documents_cannot_be_opened(client, asha):
    slot = client.post(NEW, {"title": "x", "size": 10})
    assert slot.status_code == 200
    assert client.get(f"/dashboard/documents/{Document.objects.get().pk}/").status_code == 404


def test_delete_own_document(client, asha, local_storage):
    upload(client, asha, pdf(1))
    doc = Document.objects.get()
    response = client.post(f"/dashboard/documents/{doc.pk}/delete/")
    assert response.status_code == 302 and response.url.endswith("#documentation")
    assert not Document.objects.exists() and stored(local_storage) == []


def test_cannot_delete_someone_elses_document(client, asha):
    upload(client, asha, pdf(1))
    client.force_login(make_student("bilal").user)
    assert client.post(f"/dashboard/documents/{Document.objects.get().pk}/delete/").status_code == 404
    assert Document.objects.count() == 1


# --- Delete my data -------------------------------------------------------------------

def test_delete_my_data_removes_the_files(client, asha, local_storage):
    upload(client, asha, pdf(1))
    assert "1</b> documentation PDF" in client.get(DELETE_ME).content.decode()
    client.post(DELETE_ME, {"confirm": "asha"})
    assert not Document.objects.exists() and stored(local_storage) == []


def test_delete_my_data_stops_if_storage_is_down(client, asha, monkeypatch):
    upload(client, asha, pdf(1))

    def down(self, keys):
        raise documents.StorageError("down")
    monkeypatch.setattr(documents.LocalStorage, "delete", down)
    response = client.post(DELETE_ME, {"confirm": "asha"})
    assert response.url == DELETE_ME
    assert Student.objects.filter(pk=asha.pk).exists() and Document.objects.count() == 1


# --- Supabase backend (faked HTTP) ----------------------------------------------------

class FakeResponse:
    def __init__(self, status=200, payload=None, body=b""):
        self.status_code, self._payload, self._body = status, payload, body

    def json(self):
        return self._payload

    def iter_content(self, size):
        yield self._body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def test_supabase_backend_speaks_the_storage_api(monkeypatch):
    calls = []

    def post(url, json, headers, timeout):
        calls.append(("POST", url, json))
        if "/upload/sign/" in url:
            return FakeResponse(payload={"url": "/object/upload/sign/docs/1/a.pdf?token=up"})
        return FakeResponse(payload={"signedURL": "/object/sign/docs/1/a.pdf?token=down"})

    def get(url, headers, timeout, stream):
        calls.append(("GET", url, None))
        return FakeResponse(body=b"%PDF-1.7") if url.endswith("a.pdf") else FakeResponse(400)

    def delete(url, json, headers, timeout):
        calls.append(("DELETE", url, json))
        return FakeResponse()

    monkeypatch.setattr(documents.requests, "post", post)
    monkeypatch.setattr(documents.requests, "get", get)
    monkeypatch.setattr(documents.requests, "delete", delete)
    store = documents.SupabaseStorage("https://abc.supabase.co", "service", "docs")
    doc = Document(pk=1, key="1/a.pdf", title="t")

    target = store.upload_target(doc)
    assert target.url == "https://abc.supabase.co/storage/v1/object/upload/sign/docs/1/a.pdf?token=up"
    assert target.method == "PUT" and target.headers["content-type"] == "application/pdf"
    assert store.read("1/a.pdf") == b"%PDF-1.7"
    assert store.read("1/missing.pdf") is None
    store.delete(["1/a.pdf"])
    redirect = store.open_response(doc)
    assert redirect.url == "https://abc.supabase.co/storage/v1/object/sign/docs/1/a.pdf?token=down"
    assert ("DELETE", "https://abc.supabase.co/storage/v1/object/docs", {"prefixes": ["1/a.pdf"]}) in calls
    assert ("POST", "https://abc.supabase.co/storage/v1/object/sign/docs/1/a.pdf",
            {"expiresIn": 60}) in calls


def test_supabase_errors_become_storage_errors(monkeypatch):
    monkeypatch.setattr(documents.requests, "post", lambda *a, **k: FakeResponse(500))
    store = documents.SupabaseStorage("https://abc.supabase.co", "service", "docs")
    with pytest.raises(documents.StorageError, match="HTTP 500"):
        store.upload_target(Document(pk=1, key="1/a.pdf", title="t"))


def test_supabase_is_used_when_configured(settings):
    settings.SUPABASE_URL, settings.SUPABASE_SERVICE_ROLE_KEY = "https://abc.supabase.co", "k"
    assert isinstance(documents.storage(), documents.SupabaseStorage)
