"""Where PR documentation PDFs live, and the checks every upload passes (D1, #39).

Uploads never pass through Django on staging: Vercel rejects request bodies over
4.5 MB, and documentation with screenshots is often bigger. The flow is:

1. The page asks us for an upload slot (`views.document_new`). We create a `pending`
   Document row and hand back a signed upload URL for one storage key.
2. The browser PUTs the file straight to that URL.
3. The page asks us to confirm (`views.document_confirm`). We read the stored file
   back and check it here: a real PDF, within the size limit, not password-locked.
   Only then is the row `ready`; otherwise the file and the row are deleted.

Two backends with the same five methods:
- `SupabaseStorage`: a private Supabase Storage bucket (staging). Uses the service
  role key, which never leaves the server; browsers only get short-lived signed URLs.
- `LocalStorage`: files under MEDIA_ROOT/docs, for local development and tests. Its
  "signed upload URL" is our own `document-local-upload` view with a signed token.
"""
from __future__ import annotations

import io
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import quote

import requests
from django.conf import settings
from django.core import signing
from django.http import FileResponse, HttpResponseRedirect
from django.urls import reverse
from pypdf import PdfReader
from pypdf.errors import PdfReadError

UPLOAD_SALT = "web.documents.upload"
UPLOAD_MAX_AGE = 15 * 60            # seconds a local upload token stays valid
DOWNLOAD_SECONDS = 60               # lifetime of a signed download link
TIMEOUT = 20                        # seconds per storage request


class StorageError(Exception):
    """Storage didn't do what we asked. The message is safe to log (no keys)."""


class InvalidDocument(Exception):
    """The stored file isn't an acceptable PDF. The message is shown to the student."""


@dataclass
class UploadTarget:
    url: str
    headers: dict = field(default_factory=dict)
    method: str = "PUT"


def new_key(student) -> str:
    """A storage key no one can guess or collide with: "<student id>/<random>.pdf"."""
    return f"{student.pk}/{uuid.uuid4().hex}.pdf"


def inspect_pdf(data: bytes) -> int:
    """Page count of an acceptable PDF, else InvalidDocument saying what's wrong."""
    if len(data) > settings.DOCS_MAX_BYTES:
        raise InvalidDocument(f"The file is bigger than {settings.DOCS_MAX_BYTES // 2**20} MB.")
    if not data.startswith(b"%PDF-"):
        raise InvalidDocument("That file isn't a PDF. Export your document as PDF and try again.")
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted and not reader.decrypt(""):
            raise InvalidDocument("The PDF is password-protected. Upload a copy without a password.")
        pages = len(reader.pages)
    except InvalidDocument:
        raise
    except (PdfReadError, ValueError, KeyError, TypeError, OSError) as exc:
        raise InvalidDocument("The PDF looks damaged and can't be opened. Export it again.") from exc
    if pages == 0:
        raise InvalidDocument("The PDF has no pages.")
    return pages


def download_name(title: str) -> str:
    safe = "".join(c if c.isalnum() or c in " -_." else "-" for c in title).strip() or "document"
    return f"{safe[:80]}.pdf"


class LocalStorage:
    name = "local"

    @property
    def root(self) -> Path:
        return Path(settings.MEDIA_ROOT) / "docs"

    def _path(self, key: str) -> Path:
        path = (self.root / key).resolve()
        if self.root.resolve() not in path.parents:       # keys are ours, but be strict
            raise StorageError("Storage key outside the documents folder")
        return path

    def upload_target(self, document) -> UploadTarget:
        token = signing.dumps({"id": document.pk, "key": document.key}, salt=UPLOAD_SALT)
        url = reverse("web:document-local-upload", args=[document.pk]) + f"?token={token}"
        return UploadTarget(url, {"content-type": "application/pdf"})

    def save(self, key: str, data: bytes) -> None:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def read(self, key: str) -> bytes | None:
        """The stored bytes, at most DOCS_MAX_BYTES + 1 (enough to tell it's too big)."""
        path = self._path(key)
        if not path.is_file():
            return None
        with path.open("rb") as fh:
            return fh.read(settings.DOCS_MAX_BYTES + 1)

    def delete(self, keys: list[str]) -> None:
        for key in keys:
            self._path(key).unlink(missing_ok=True)

    def open_response(self, document):
        return FileResponse(self._path(document.key).open("rb"), content_type="application/pdf",
                            filename=download_name(document.title))


class SupabaseStorage:
    """Supabase Storage REST API (storage/v1), private bucket, service role key."""
    name = "supabase"

    def __init__(self, url: str, service_key: str, bucket: str):
        self.base = f"{url}/storage/v1"
        self.bucket = bucket
        self.headers = {"Authorization": f"Bearer {service_key}", "apikey": service_key}

    def _object(self, key: str) -> str:
        return f"{self.bucket}/{quote(key)}"

    def _post(self, path: str, payload: dict) -> dict:
        try:
            response = requests.post(f"{self.base}/{path}", json=payload, headers=self.headers,
                                     timeout=TIMEOUT)
        except requests.RequestException as exc:
            raise StorageError(f"Storage unreachable: {type(exc).__name__}") from exc
        if response.status_code >= 300:
            raise StorageError(f"Storage refused {path.split('/')[0]}: HTTP {response.status_code}")
        return response.json()

    def upload_target(self, document) -> UploadTarget:
        data = self._post(f"object/upload/sign/{self._object(document.key)}", {})
        # `url` is relative and already carries the upload token.
        return UploadTarget(f"{self.base}{data['url']}",
                            {"content-type": "application/pdf", "x-upsert": "false"})

    def read(self, key: str) -> bytes | None:
        try:
            response = requests.get(f"{self.base}/object/{self._object(key)}", headers=self.headers,
                                    timeout=TIMEOUT, stream=True)
        except requests.RequestException as exc:
            raise StorageError(f"Storage unreachable: {type(exc).__name__}") from exc
        with response:
            if response.status_code in (400, 404):         # Supabase says 400 for "not found"
                return None
            if response.status_code >= 300:
                raise StorageError(f"Storage refused download: HTTP {response.status_code}")
            data = bytearray()
            for chunk in response.iter_content(64 * 1024):
                data += chunk
                if len(data) > settings.DOCS_MAX_BYTES:
                    break
            return bytes(data)

    def delete(self, keys: list[str]) -> None:
        if not keys:
            return
        try:
            response = requests.delete(f"{self.base}/object/{self.bucket}", json={"prefixes": keys},
                                       headers=self.headers, timeout=TIMEOUT)
        except requests.RequestException as exc:
            raise StorageError(f"Storage unreachable: {type(exc).__name__}") from exc
        if response.status_code >= 300:
            raise StorageError(f"Storage refused delete: HTTP {response.status_code}")

    def open_response(self, document):
        data = self._post(f"object/sign/{self._object(document.key)}",
                          {"expiresIn": DOWNLOAD_SECONDS})
        return HttpResponseRedirect(f"{self.base}{data['signedURL']}")


def storage() -> LocalStorage | SupabaseStorage | None:
    """The configured backend, or None when documents aren't set up on this server."""
    if settings.SUPABASE_URL and settings.SUPABASE_SERVICE_ROLE_KEY:
        return SupabaseStorage(settings.SUPABASE_URL, settings.SUPABASE_SERVICE_ROLE_KEY,
                               settings.SUPABASE_DOCS_BUCKET)
    if settings.DOCS_LOCAL_STORAGE:
        return LocalStorage()
    return None
