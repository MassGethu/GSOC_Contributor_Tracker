"""Data model — docs/API.md §6 is the source of truth. Change it there first."""
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import F, Q
from encrypted_fields.fields import EncryptedTextField

SOURCES = ["hackatime", "chatgpt", "claude_web", "gemini", "codex", "claude_code", "antigravity"]
KINDS = ["human", "agent"]


class Student(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    github_username = models.CharField(max_length=39, unique=True)
    # Encrypted at rest (key derived from DJANGO_SECRET_KEY + DJANGO_FIELD_ENCRYPTION_SALT).
    # null=True: the encrypted field stores "not connected" as NULL, not "".
    hackatime_access_token = EncryptedTextField(null=True, blank=True)
    hackatime_last_synced = models.DateTimeField(null=True, blank=True)
    # Set by the M2 consent page. No ingest token until this is set.
    consented_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["github_username"]   # alphabetical, never by hours (master context §6)

    def __str__(self):
        return self.github_username

    @property
    def hackatime_connected(self) -> bool:
        return bool(self.hackatime_access_token)


class TrackedRepo(models.Model):
    student = models.ForeignKey(Student, related_name="repos", on_delete=models.CASCADE)
    full_name = models.CharField(max_length=140)              # "learningequality/kolibri"
    hackatime_project = models.CharField(max_length=140)      # usually the folder name
    # B5: latest PRs by the student on this repo, newest first, from GitHub's public
    # search API: [{"number", "title", "url", "state": open|merged|closed, "created_at"}].
    # Refreshed hourly by `sync_github_prs`; pages never call GitHub themselves.
    recent_prs = models.JSONField(default=list, blank=True)
    prs_checked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        unique_together = [("student", "full_name")]
        ordering = ["full_name"]

    def __str__(self):
        return self.full_name


class ActivityInterval(models.Model):
    SOURCES = [(s, s) for s in SOURCES]

    student = models.ForeignKey(Student, on_delete=models.CASCADE)
    repo = models.ForeignKey(TrackedRepo, on_delete=models.CASCADE)
    source = models.CharField(max_length=20, choices=SOURCES)
    kind = models.CharField(max_length=10, choices=[(k, k) for k in KINDS])
    start = models.DateTimeField(db_index=True)
    end = models.DateTimeField()
    ref = models.CharField(max_length=64)
    received_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            # Idempotency key (API.md §3): same key + later end extends the row.
            models.UniqueConstraint(fields=["student", "source", "ref", "start"],
                                    name="uniq_interval"),
            # Safety net under the ingest validation: never store an empty or
            # reversed interval, whoever writes it.
            models.CheckConstraint(condition=Q(end__gt=F("start")),
                                   name="interval_end_after_start"),
        ]
        indexes = [
            # Dashboard queries: one student's intervals in the last 7 days (B5).
            models.Index(fields=["student", "start"], name="interval_student_start"),
        ]

    def __str__(self):
        return f"{self.student} {self.source} {self.start:%Y-%m-%d %H:%M}–{self.end:%H:%M}"

    def clean(self):
        # The DB can't express "repo belongs to the same student"; check it here
        # (admin forms call this; the ingest serializer must check it too).
        if self.repo_id and self.student_id and self.repo.student_id != self.student_id:
            raise ValidationError({"repo": "This repo is registered to a different student."})
