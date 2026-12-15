"""Validate Google documentation links and read shared Google Docs for summaries."""
from __future__ import annotations

import re
from urllib.parse import parse_qs, urlsplit

import requests

TIMEOUT = 10                       # seconds for Google to answer the check
_GOOGLE_ID = r"[A-Za-z0-9_-]{20,100}"
_DOC_PATH = re.compile(rf"^/document/(?:u/\d+/)?d/({_GOOGLE_ID})(?:/|$)")
_DRIVE_FILE = re.compile(rf"/file/(?:u/\d+/)?d/({_GOOGLE_ID})(?:/(?:view|preview|edit))?/?")
_DRIVE_FOLDER = re.compile(rf"/drive/(?:u/\d+/)?folders/({_GOOGLE_ID})/?")
_ALLOWED_LINKS = "Only Google Docs document links and Google Drive file or folder links are accepted."


class InvalidLink(Exception):
    """The documentation link couldn't be accepted. The message is shown to the student."""


class NotShared(InvalidLink):
    """Google won't give the text to someone signed out: private, or deleted."""


class GoogleDown(InvalidLink):
    """Google didn't answer. Try again later; says nothing about the doc."""


def parse_link(link: str) -> tuple[str, str]:
    """Return the item ID and its canonical Drive URL (empty for Google Docs)."""
    link = link.strip()
    if not link:
        raise InvalidLink("Paste the link to your Google Doc or Google Drive item.")
    try:
        parts = urlsplit(link if "://" in link else f"https://{link}")
    except ValueError as exc:
        raise InvalidLink(_ALLOWED_LINKS) from exc
    if parts.scheme != "https" or parts.netloc.lower() not in {"docs.google.com", "drive.google.com"}:
        raise InvalidLink(_ALLOWED_LINKS)
    if parts.hostname == "drive.google.com":
        return _parse_drive_link(parts.path, parts.query)
    if parts.path.startswith("/document/d/e/"):
        raise InvalidLink("That's a “Publish to the web” link. Use the normal Share link instead.")
    match = _DOC_PATH.match(parts.path)
    if match is None:
        raise InvalidLink("That isn't a Google Docs document link. Sheets and Slides aren't "
                          "supported; open the doc and copy the link from Share.")
    return match.group(1), ""


def _parse_drive_link(path: str, query: str) -> tuple[str, str]:
    params = parse_qs(query, keep_blank_values=True)
    file = _DRIVE_FILE.fullmatch(path)
    folder = _DRIVE_FOLDER.fullmatch(path)
    if file:
        item_id = file.group(1)
        share_path = f"/file/d/{item_id}/view"
    elif folder:
        item_id = folder.group(1)
        share_path = f"/drive/folders/{item_id}"
    elif path == "/open" and len(params.get("id", [])) == 1 and re.fullmatch(_GOOGLE_ID, params["id"][0]):
        item_id = params["id"][0]
        share_path = f"/open?id={item_id}"
    else:
        raise InvalidLink("Copy a Google Drive file or folder link from Share.")

    # Some older links require this key for viewers to open the item.
    keys = params.get("resourcekey")
    if keys is not None:
        if len(keys) != 1 or not re.fullmatch(r"[A-Za-z0-9_-]{1,200}", keys[0]):
            raise InvalidLink("Copy a fresh Google Drive link from Share.")
        separator = "&" if path == "/open" else "?"
        share_path += f"{separator}resourcekey={keys[0]}"
    return item_id, f"https://drive.google.com{share_path}"


def export_url(doc_id: str) -> str:
    return f"https://docs.google.com/document/d/{doc_id}/export?format=txt"


def _open_export(doc_id: str):
    """The streamed plain-text export, or NotShared / GoogleDown saying what to fix."""
    try:
        response = requests.get(export_url(doc_id), timeout=TIMEOUT, stream=True,
                                allow_redirects=True)
    except requests.RequestException as exc:
        raise GoogleDown("Google didn't answer when we checked the link. Try again in a "
                         "minute.") from exc
    readable = (response.status_code == 200
                and response.headers.get("content-type", "").startswith("text/plain"))
    if readable:
        return response
    response.close()
    if response.status_code == 404:
        raise NotShared("Google says that document doesn't exist. Check the link.")
    # Anything else is Google's sign-in page or "you need access": the doc is private.
    raise NotShared("That doc isn't shared yet. In Google Docs, click Share → General "
                    "access → “Anyone with the link” (Viewer), then add it again.")


def check_shared(doc_id: str) -> None:
    """Pass if anyone with the link can read the doc, else InvalidLink saying what to fix."""
    with _open_export(doc_id):
        pass


def fetch_text(doc_id: str, limit: int) -> tuple[str, bool]:
    """The doc's plain text, at most `limit` characters, and whether it was cut short.
    Raises NotShared or GoogleDown like `check_shared`."""
    with _open_export(doc_id) as response:
        data = bytearray()
        for chunk in response.iter_content(16 * 1024):
            data += chunk
            if len(data) > limit * 4 + 4:            # UTF-8: at most 4 bytes per character
                break
    text = data.decode("utf-8", errors="ignore").lstrip("\ufeff").replace("\r\n", "\n").strip()
    return text[:limit], len(text) > limit
