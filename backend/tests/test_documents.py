"""D1 (#39): PR documentation as Google Doc links: parsing, the sharing check, adding,
replacing, removing, who sees what, and Delete my data. Google is faked; no network."""
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
import requests
from django.contrib.auth import get_user_model

from tracker.models import Document, PullRequest, Student, TrackedRepo
from web import documents, summaries

pytestmark = pytest.mark.django_db
ADD, DELETE_ME = "/dashboard/documents/add/", "/dashboard/settings/delete/"
WHEN = datetime(2026, 11, 20, tzinfo=UTC)
DOC_ID = "1AbCdEfGhIjKlMnOpQrStUvWxYz0123456789_-xyz"
LINK = f"https://docs.google.com/document/d/{DOC_ID}/edit?usp=sharing"


class FakeGoogle:
    """Stands in for requests.get against the export URL."""
    def __init__(self, status=200, content_type="text/plain; charset=utf-8", error=None,
                 text="\ufeffWhat this PR does\r\nIt fixes the flaky test."):
        self.status_code, self.error, self.text = status, error, text
        self.headers = {"content-type": content_type}
        self.urls = []
        self.closed = False

    def __call__(self, url, **kwargs):
        self.urls.append(url)
        if self.error:
            raise self.error
        return self

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
        return False

    def close(self):
        self.closed = True

    def iter_content(self, size):
        data = self.text.encode()
        yield from (data[i:i + size] for i in range(0, len(data), size))


@pytest.fixture
def google(monkeypatch):
    fake = FakeGoogle()
    monkeypatch.setattr(documents.requests, "get", fake)
    return fake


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


@pytest.fixture
def asha(client):
    student = make_student("asha")
    client.force_login(student.user)
    return student


def add(client, student, link=LINK, title="My PR notes", pr="mine", json=False):
    if pr == "mine":
        pr = PullRequest.objects.get(repo__student=student).pk
    headers = {"HTTP_ACCEPT": "application/json"} if json else {}
    return client.post(ADD, {"title": title, "pr": pr or "", "link": link}, **headers)


# --- Parsing links --------------------------------------------------------------------

@pytest.mark.parametrize("link", [
    LINK,
    f"https://docs.google.com/document/d/{DOC_ID}",
    f"https://docs.google.com/document/u/1/d/{DOC_ID}/edit#heading=h.1",
    f"docs.google.com/document/d/{DOC_ID}/view",
    f"  {LINK}  ",
])
def test_parse_normal_docs_links(link):
    assert documents.parse_link(link) == (DOC_ID, "")


@pytest.mark.parametrize("link, says", [
    ("", "Paste the link"),
    ("https://drive.google.com/drive/my-drive", "file or folder link from Share"),
    ("https://drive.google.com/open?id=short", "file or folder link from Share"),
    (f"https://drive.google.com.evil.example/file/d/{DOC_ID}/view", "Only Google Docs"),
    (f"https://drive.google.com@evil.example/file/d/{DOC_ID}/view", "Only Google Docs"),
    (f"ftp://drive.google.com/file/d/{DOC_ID}/view", "Only Google Docs"),
    ("https://[drive.google.com", "Only Google Docs"),
    (f"https://docs.google.com/document/d/e/{DOC_ID}/pub", "Publish to the web"),
    (f"https://docs.google.com/spreadsheets/d/{DOC_ID}/edit", "Sheets and Slides"),
    (f"https://evil.example/document/d/{DOC_ID}/edit", "Only Google Docs"),
    (f"https://docs.google.com.evil.example/document/d/{DOC_ID}", "Only Google Docs"),
    ("https://docs.google.com/document/d/short/edit", "isn't a Google Docs document"),
    ("javascript:alert(1)", "Only Google Docs"),
])
def test_parse_link_refuses(link, says):
    with pytest.raises(documents.InvalidLink, match=says):
        documents.parse_link(link)


# --- The sharing check ----------------------------------------------------------------

def test_shared_doc_passes_and_only_google_is_asked(google):
    documents.check_shared(DOC_ID)
    assert google.urls == [f"https://docs.google.com/document/d/{DOC_ID}/export?format=txt"]


def test_fetch_text_cleans_and_trims(google):
    assert documents.fetch_text(DOC_ID, 1000) == ("What this PR does\nIt fixes the flaky test.", False)
    google.text = "é" * 50
    assert documents.fetch_text(DOC_ID, 10) == ("é" * 10, True)


@pytest.mark.parametrize("fake, says", [
    (FakeGoogle(200, "text/html"), "isn't shared yet"),        # Google's sign-in page
    (FakeGoogle(401), "isn't shared yet"),
    (FakeGoogle(404, "text/html"), "doesn't exist"),
    (FakeGoogle(error=requests.ConnectionError()), "didn't answer"),
])
def test_unreadable_docs_are_refused(monkeypatch, fake, says):
    monkeypatch.setattr(documents.requests, "get", fake)
    with pytest.raises(documents.InvalidLink, match=says):
        documents.check_shared(DOC_ID)


# --- Adding ---------------------------------------------------------------------------

def test_add_link_to_a_pr(client, asha, google):
    response = add(client, asha)
    assert response.status_code == 302 and response.url == "/dashboard/students/asha/#documentation"
    doc = Document.objects.get()
    assert (doc.title, doc.google_id) == ("My PR notes", DOC_ID)
    assert doc.url == f"https://docs.google.com/document/d/{DOC_ID}/edit"

    html = client.get("/dashboard/students/asha/").content.decode()
    assert "My PR notes" in html and "Documented" in html and doc.url in html
    assert "Needs `documents`" not in html                   # template comment never leaks


@pytest.mark.parametrize("share_path, canonical_path", [
    (f"/file/d/{DOC_ID}/view?usp=sharing&resourcekey=0-example",
     f"/file/d/{DOC_ID}/view?resourcekey=0-example"),
    (f"/drive/u/1/folders/{DOC_ID}?usp=drive_link", f"/drive/folders/{DOC_ID}"),
    (f"/open?id={DOC_ID}&resourcekey=0-example", f"/open?id={DOC_ID}&resourcekey=0-example"),
])
def test_add_drive_share_links(client, asha, google, share_path, canonical_path):
    base = "https://drive.google.com"
    response = add(client, asha, link=base + share_path, json=True)
    assert response.status_code == 200
    doc = Document.objects.get()
    assert doc.google_id == DOC_ID
    assert doc.url == base + canonical_path
    assert not google.urls
    assert not summaries.due(WHEN).exists()

    html = client.get("/dashboard/students/asha/").content.decode()
    assert f'href="{doc.url.replace("&", "&amp;")}"' in html
    assert "No AI summary yet." not in html


def test_add_answers_json_for_the_page_script(client, asha, google):
    assert add(client, asha, json=True).json() == {"redirect": "/dashboard/students/asha/#documentation"}
    google.status_code = 403
    response = add(client, asha, json=True)
    assert response.status_code == 400 and "isn't shared yet" in response.json()["error"]


def test_general_document_has_no_pr(client, asha, google):
    add(client, asha, title="Week 3 report", pr=None)
    assert Document.objects.get().pull_request is None
    assert "General document" in client.get("/dashboard/students/asha/").content.decode()


def test_new_link_for_same_pr_replaces_the_old_one(client, asha, google):
    add(client, asha, title="First draft")
    add(client, asha, title="Final")
    assert list(Document.objects.values_list("title", flat=True)) == ["Final"]


def test_summary_worker_does_not_restore_doc_replaced_with_drive_link(client, asha, google):
    assert add(client, asha).status_code == 302
    old_doc = Document.objects.get()
    drive_url = f"https://drive.google.com/file/d/{'b' * 30}/view"

    def replace_during_summary(title, text, trimmed):
        response = add(client, asha, link=drive_url, title="Drive replacement", json=True)
        assert response.status_code == 200
        assert not Document.objects.filter(pk=old_doc.pk).exists()
        return "Summary of the replaced document"

    ai = SimpleNamespace(model="fake-model", summarise=replace_during_summary)
    counts = summaries.run(WHEN, ai)

    replacement = Document.objects.get(pull_request=old_doc.pull_request)
    assert replacement.url == drive_url
    assert replacement.summary == ""
    assert counts["summarised"] == 0


def test_private_doc_is_refused_with_sharing_steps(client, asha, google):
    google.headers["content-type"] = "text/html"
    response = add(client, asha)
    assert response.status_code == 302 and not Document.objects.exists()
    html = client.get(response.url).content.decode()
    assert "Anyone with the link" in html


@pytest.mark.parametrize("fields, says", [
    ({"title": "", "link": LINK}, "title"),
    ({"title": "x", "link": "https://example.com/doc"}, "Only Google Docs"),
])
def test_add_rejects_bad_fields(client, asha, google, fields, says):
    response = client.post(ADD, fields, HTTP_ACCEPT="application/json")
    assert response.status_code == 400 and says in response.json()["error"]
    assert not Document.objects.exists()


def test_cannot_attach_to_someone_elses_pr(client, asha, google):
    other = make_student("bilal")
    pr = PullRequest.objects.get(repo__student=other)
    response = client.post(ADD, {"title": "x", "link": LINK, "pr": pr.pk},
                           HTTP_ACCEPT="application/json")
    assert response.status_code == 400 and "isn't one of yours" in response.json()["error"]


def test_pr_removed_during_sharing_check_returns_form_error(client, asha, monkeypatch):
    repo = TrackedRepo.objects.get(student=asha)
    pr = PullRequest.objects.get(repo=repo)

    def remove_repo_during_check(doc_id):
        repo.delete()

    monkeypatch.setattr(documents, "check_shared", remove_repo_during_check)
    response = add(client, asha, pr=pr.pk, json=True)

    assert response.status_code == 400
    assert response.json() == {"error": "That pull request isn't one of yours."}
    assert not Document.objects.exists()


def test_adding_needs_sign_in_and_consent(client, google):
    assert client.post(ADD, {"title": "x", "link": LINK}).status_code == 302   # to sign in
    client.force_login(make_student("chen", consented=False).user)
    assert client.post(ADD, {"title": "x", "link": LINK}).status_code == 404
    assert not Document.objects.exists()


# --- Who sees what, removing ----------------------------------------------------------

def test_other_members_see_the_link_but_no_form(client, asha, google):
    add(client, asha)
    client.force_login(make_student("bilal").user)
    page = client.get("/dashboard/students/asha/").content.decode()
    assert "My PR notes" in page and DOC_ID in page
    assert "data-docs-add" not in page and "Remove" not in page


def test_remove_own_link(client, asha, google):
    add(client, asha)
    response = client.post(f"/dashboard/documents/{Document.objects.get().pk}/delete/")
    assert response.status_code == 302 and response.url.endswith("#documentation")
    assert not Document.objects.exists()


def test_cannot_remove_someone_elses_link(client, asha, google):
    add(client, asha)
    client.force_login(make_student("bilal").user)
    assert client.post(f"/dashboard/documents/{Document.objects.get().pk}/delete/").status_code == 404
    assert Document.objects.count() == 1


def test_delete_my_data_removes_the_links(client, asha, google):
    add(client, asha)
    assert "1</b> documentation link" in client.get(DELETE_ME).content.decode()
    client.post(DELETE_ME, {"confirm": "asha"})
    assert not Document.objects.exists()
