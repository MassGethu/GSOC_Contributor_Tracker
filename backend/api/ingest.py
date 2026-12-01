"""Strict validation and storage for POST /api/v1/ingest/ — docs/API.md §3.

Validation is hand-written rather than a DRF serializer on purpose: DRF ignores
unknown keys by default, and the contract says unknown keys anywhere must be a 400
(master context rule 2: a client that sends extra data fails loudly, never leaks).
Error keys follow the contract's shape, e.g. "intervals[2].end".
"""
import re
from dataclasses import dataclass
from datetime import datetime, timedelta

from django.db import transaction
from django.utils import timezone

from tracker.models import KINDS, SOURCES, ActivityInterval, Student, TrackedRepo

CLIENT_NAMES = {"companion", "extension"}
CLIENT_SOURCES = set(SOURCES) - {"hackatime"}   # hackatime is pulled by the server only
MAX_INTERVALS = 500
MAX_LENGTH = timedelta(minutes=60)
MAX_FUTURE = timedelta(minutes=5)
MAX_AGE = timedelta(days=14)
REF_RE = re.compile(r"^[0-9a-f]{64}$")
MAX_VERSION_LENGTH = 32

TOP_KEYS = {"client", "source", "repo", "intervals"}
CLIENT_KEYS = {"name", "version"}
INTERVAL_KEYS = {"start", "end", "kind", "ref"}


class Errors(dict):
    def add(self, key: str, message: str) -> None:
        self.setdefault(key, []).append(message)


@dataclass(frozen=True)
class CleanInterval:
    start: datetime
    end: datetime
    kind: str
    ref: str


@dataclass(frozen=True)
class CleanPayload:
    source: str
    repo: str
    intervals: list[CleanInterval]


def _check_keys(obj: dict, allowed: set[str], prefix: str, errors: Errors) -> None:
    for key in sorted(set(obj) - allowed):
        errors.add(f"{prefix}{key}", "unknown field")
    for key in sorted(allowed - set(obj)):
        errors.add(f"{prefix}{key}", "this field is required")


def _parse_utc(value, key: str, errors: Errors) -> datetime | None:
    if not isinstance(value, str) or not value.endswith("Z"):
        errors.add(key, "must be an ISO-8601 UTC timestamp ending in Z")
        return None
    try:
        parsed = datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError:
        errors.add(key, "must be an ISO-8601 UTC timestamp ending in Z")
        return None
    return parsed


def validate(data, now: datetime | None = None) -> tuple[CleanPayload | None, Errors]:
    """Check the payload against every rule in API.md §3 except repo registration
    (that needs the student, and is a 422 rather than a 400)."""
    now = now or timezone.now()
    errors = Errors()
    if not isinstance(data, dict):
        errors.add("non_field_errors", "body must be a JSON object")
        return None, errors

    _check_keys(data, TOP_KEYS, "", errors)

    client = data.get("client")
    if "client" in data:
        if not isinstance(client, dict):
            errors.add("client", "must be an object")
        else:
            _check_keys(client, CLIENT_KEYS, "client.", errors)
            if "name" in client and client["name"] not in CLIENT_NAMES:
                errors.add("client.name", 'must be "companion" or "extension"')
            version = client.get("version")
            if "version" in client and not (
                    isinstance(version, str) and 0 < len(version) <= MAX_VERSION_LENGTH):
                errors.add("client.version", f"must be a string of 1–{MAX_VERSION_LENGTH} characters")

    source = data.get("source")
    if "source" in data and source not in CLIENT_SOURCES:
        errors.add("source", "must be one of: " + ", ".join(sorted(CLIENT_SOURCES)))

    repo = data.get("repo")
    if "repo" in data and not (isinstance(repo, str) and repo.count("/") == 1
                               and all(repo.split("/"))):
        errors.add("repo", 'must be "owner/name"')

    clean: list[CleanInterval] = []
    intervals = data.get("intervals")
    if "intervals" in data:
        if not isinstance(intervals, list):
            errors.add("intervals", "must be a list")
        elif not 1 <= len(intervals) <= MAX_INTERVALS:
            errors.add("intervals", f"must contain 1–{MAX_INTERVALS} items")
        else:
            for i, item in enumerate(intervals):
                interval = _validate_interval(item, f"intervals[{i}]", now, errors)
                if interval:
                    clean.append(interval)

    if errors:
        return None, errors
    return CleanPayload(source=source, repo=repo, intervals=clean), errors


def _validate_interval(item, prefix: str, now: datetime, errors: Errors) -> CleanInterval | None:
    if not isinstance(item, dict):
        errors.add(prefix, "must be an object")
        return None
    before = len(errors)
    _check_keys(item, INTERVAL_KEYS, f"{prefix}.", errors)
    start = _parse_utc(item["start"], f"{prefix}.start", errors) if "start" in item else None
    end = _parse_utc(item["end"], f"{prefix}.end", errors) if "end" in item else None

    if start and end:
        if end <= start:
            errors.add(f"{prefix}.end", "must be after start")
        elif end - start > MAX_LENGTH:
            errors.add(f"{prefix}.end", "interval must be at most 60 minutes")
        if end > now + MAX_FUTURE:
            errors.add(f"{prefix}.end", "must not be more than 5 minutes in the future")
        if start < now - MAX_AGE:
            errors.add(f"{prefix}.start", "must not be older than 14 days")

    if "kind" in item and item["kind"] not in KINDS:
        errors.add(f"{prefix}.kind", 'must be "human" or "agent"')
    if "ref" in item and not (isinstance(item["ref"], str) and REF_RE.match(item["ref"])):
        errors.add(f"{prefix}.ref", "must be a sha256 hex digest (64 lowercase hex characters)")

    if len(errors) > before:
        return None
    return CleanInterval(start=start, end=end, kind=item["kind"], ref=item["ref"])


def find_repo(student: Student, full_name: str) -> TrackedRepo | None:
    # GitHub owner/repo names are case-insensitive.
    return student.repos.filter(full_name__iexact=full_name).first()


@transaction.atomic
def store(student: Student, repo: TrackedRepo, payload: CleanPayload) -> dict[str, int]:
    """Upsert intervals by (student, source, ref, start). A later end extends the
    stored row (a session that kept growing); anything else is a duplicate."""
    counts = {"accepted": 0, "updated": 0, "duplicates": 0}
    refs = {i.ref for i in payload.intervals}
    existing = {
        (row.ref, row.start): row
        for row in ActivityInterval.objects.select_for_update().filter(
            student=student, source=payload.source, ref__in=refs)
    }
    for interval in payload.intervals:
        key = (interval.ref, interval.start)
        row = existing.get(key)
        if row is None:
            existing[key] = ActivityInterval.objects.create(
                student=student, repo=repo, source=payload.source, kind=interval.kind,
                start=interval.start, end=interval.end, ref=interval.ref)
            counts["accepted"] += 1
        elif interval.end > row.end:
            row.end = interval.end
            row.save(update_fields=["end"])
            counts["updated"] += 1
        else:
            counts["duplicates"] += 1
    return counts
