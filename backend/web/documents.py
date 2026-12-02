"""PR documentation as Google Doc links (D1, #39).

Students write their documentation in Google Docs and paste the link. We keep only the
document's id and rebuild the URL ourselves, so a stored link can only ever point at
docs.google.com (no arbitrary URLs on member pages, nothing for us to fetch but Google).

When a link is added we check that Google serves the document's plain text to someone
who isn't signed in, i.e. it's shared as "anyone with the link can view". That is what
lets mentors open it without asking for access, and what the AI summary (D2) will read.
"""
from __future__ import annotations

import re
from urllib.parse import urlsplit

import requests

TIMEOUT = 10                       # seconds for Google to answer the check
_ID = re.compile(r"/document/(?:u/\d+/)?d/([A-Za-z0-9_-]{20,100})(?:/|$)")


class InvalidLink(Exception):
    """The link isn't a usable Google Doc. The message is shown to the student."""


def google_id(link: str) -> str:
    """The document id from any normal Google Docs URL, else InvalidLink."""
    link = link.strip()
    if not link:
        raise InvalidLink("Paste the link to your Google Doc.")
    parts = urlsplit(link if "://" in link else f"https://{link}")
    host = (parts.hostname or "").lower()
    if host == "drive.google.com":
        raise InvalidLink("That's a file in Google Drive, not a Google Doc. Open it and choose "
                          "File → Save as Google Docs, then share that link.")
    if host != "docs.google.com":
        raise InvalidLink("Only Google Docs links are accepted (docs.google.com/document/…).")
    if parts.path.startswith("/document/d/e/"):
        raise InvalidLink("That's a “Publish to the web” link. Use the normal Share link instead.")
    match = _ID.search(parts.path)
    if not parts.path.startswith("/document/") or match is None:
        raise InvalidLink("That isn't a Google Docs document link. Sheets and Slides aren't "
                          "supported; open the doc and copy the link from Share.")
    return match.group(1)


def export_url(doc_id: str) -> str:
    return f"https://docs.google.com/document/d/{doc_id}/export?format=txt"


def check_shared(doc_id: str) -> None:
    """Pass if anyone with the link can read the doc, else InvalidLink saying what to fix."""
    try:
        response = requests.get(export_url(doc_id), timeout=TIMEOUT, stream=True,
                                allow_redirects=True)
    except requests.RequestException as exc:
        raise InvalidLink("Google didn't answer when we checked the link. Try again in a "
                          "minute.") from exc
    with response:
        readable = (response.status_code == 200
                    and response.headers.get("content-type", "").startswith("text/plain"))
        if readable:
            return
        if response.status_code == 404:
            raise InvalidLink("Google says that document doesn't exist. Check the link.")
    # Anything else is Google's sign-in page or "you need access": the doc is private.
    raise InvalidLink("That doc isn't shared yet. In Google Docs, click Share → General "
                      "access → “Anyone with the link” (Viewer), then add it again.")
