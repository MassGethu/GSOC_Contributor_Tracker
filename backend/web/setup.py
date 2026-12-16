"""Is my setup working? One row per client, from what the server has actually received.

Students paste a token into the extension and the companion and then have no way to tell
whether anything arrived. This answers that from the database: the newest `received_at`
per client, plus Hackatime's connection state. Nothing here calls out to anything.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from django.db.models import Count, Max

from tracker.models import ActivityInterval, Student

FRESH = timedelta(days=2)       # newer than this reads as "working"


@dataclass
class Client:
    key: str
    name: str
    what: str                   # what it tracks, in plain words
    sources: tuple
    last: datetime | None = None
    intervals: int = 0
    connected: bool = True      # Hackatime only: is the account linked at all
    now: datetime | None = None

    @property
    def state(self) -> str:
        """working · quiet (data, but not lately) · waiting (connected, nothing yet) · off."""
        if not self.connected:
            return "off"
        if self.last is None:
            return "waiting"
        return "working" if self.now - self.last <= FRESH else "quiet"


def check(student: Student, now: datetime) -> list[Client]:
    clients = [
        Client("extension", "Browser extension", "Time in tagged AI chats",
               ("chatgpt", "claude_web", "gemini")),
        Client("companion", "Companion", "Claude Code, Codex and Antigravity sessions in your repo",
               ("codex", "claude_code", "antigravity")),
        Client("hackatime", "Hackatime", "Editor time, pulled every hour", ("hackatime",),
               connected=student.hackatime_connected),
    ]
    seen = {row["source"]: row for row in
            ActivityInterval.objects.filter(student=student)
            .values("source").annotate(last=Max("received_at"), n=Count("id"))}
    for client in clients:
        client.now = now
        rows = [seen[s] for s in client.sources if s in seen]
        client.last = max((r["last"] for r in rows), default=None)
        client.intervals = sum(r["n"] for r in rows)
        if client.key == "hackatime" and student.hackatime_last_synced:
            # A sync that found nothing still proves the connection works.
            client.last = max(filter(None, [client.last, student.hackatime_last_synced]))
    return clients


STEPS = [("sign-in", "Sign in"), ("privacy", "Privacy"), ("repos", "Your repo"),
         ("token", "Connect")]


def onboarding(student: Student | None) -> dict | None:
    """Where this student is in onboarding, or None once anything has arrived (done)."""
    if student is None:
        return None
    done = {"sign-in": True, "privacy": student.consented_at is not None,
            "repos": student.consented_at is not None and student.repos.exists()}
    done["token"] = done["repos"] and ActivityInterval.objects.filter(student=student).exists()
    if done["token"]:
        return None
    current = next(key for key, _ in STEPS if not done[key])
    return {"steps": [{"key": k, "label": label, "done": done[k], "current": k == current}
                      for k, label in STEPS], "current": current}
