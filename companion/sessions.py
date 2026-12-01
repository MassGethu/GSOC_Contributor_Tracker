"""Shared pieces for the agent-log parsers (C2). Formats: docs/formats.md.

A parser turns one session file into a `Session`: where it ran (`cwd`) and when the
human typed (`human`). Nothing else leaves the parser: no message text, no file names.
`Session.intervals()` applies the shared time rule from core/intervals.py.
"""
from __future__ import annotations

import hashlib
import io
import json
import logging
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from core.intervals import Interval, sessionize, split_long

log = logging.getLogger(__name__)

try:                                    # Python 3.14+
    from compression import zstd as _zstd
except ImportError:
    try:                                # older Pythons: the `zstandard` package
        import zstandard as _zstandard  # (installed with the companion, see pyproject)
    except ImportError:
        _zstandard = None

    class _ZstandardShim:
        @staticmethod
        def decompress(data: bytes) -> bytes:
            # stream_reader also handles frames that don't record their size.
            with _zstandard.ZstdDecompressor().stream_reader(io.BytesIO(data)) as reader:
                return reader.read()

    _zstd = _ZstandardShim() if _zstandard is not None else None


class CompressedUnsupported(Exception):
    """A .zst file on a Python without zstd support."""


@dataclass
class Session:
    source: str                 # "claude_code" or "codex" (API.md §3 source keys)
    session_id: str             # never sent; only its hash is (see `ref`)
    cwd: str
    path: Path
    human: list[datetime] = field(default_factory=list)

    @property
    def ref(self) -> str:
        """API.md §3: sha256("<source>:<session id>") as hex."""
        return hashlib.sha256(f"{self.source}:{self.session_id}".encode()).hexdigest()

    def intervals(self) -> list[Interval]:
        """Human activity blocks, cut to the API's 60-minute maximum."""
        return split_long(sessionize(self.human))


def parse_ts(value) -> datetime | None:
    """ISO-8601 UTC timestamp -> aware datetime; None if missing or malformed."""
    if not isinstance(value, str) or not value:
        return None
    try:
        # Python 3.10's fromisoformat doesn't accept a trailing "Z".
        ts = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return ts if ts.tzinfo is not None else None


def read_records(path: Path) -> Iterator[dict]:
    """Yield each JSON object in a .jsonl (or .jsonl.zst) file.

    Malformed lines are skipped, not fatal: an agent may be mid-write when we scan,
    and formats change between versions (docs/formats.md, "Both").
    """
    if path.suffix == ".zst":
        if _zstd is None:
            raise CompressedUnsupported(str(path))
        text = io.TextIOWrapper(io.BytesIO(_zstd.decompress(path.read_bytes())),
                                encoding="utf-8", errors="replace")
    else:
        text = path.open(encoding="utf-8", errors="replace")
    with text:
        for line in text:
            line = line.strip()
            if not line:
                continue
            try:
                record = json.loads(line)
            except ValueError:
                continue
            if isinstance(record, dict):
                yield record


def zstd_supported() -> bool:
    return _zstd is not None
