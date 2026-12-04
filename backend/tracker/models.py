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
    prs_checked_at = models.DateTimeField(null=True, blank=True)   # last successful PR sync

    class Meta:
        unique_together = [("student", "full_name")]
        ordering = ["full_name"]

    def __str__(self):
        return self.full_name


class PullRequest(models.Model):
    """The student's PRs on a registered repo, from GitHub's public search API. Upserted
    hourly by `sync_github_prs` (up to 100 newest per repo); pages never call GitHub."""
    STATES = [("open", "open"), ("merged", "merged"), ("closed", "closed")]

    repo = models.ForeignKey(TrackedRepo, related_name="pull_requests", on_delete=models.CASCADE)
    number = models.PositiveIntegerField()
    title = models.CharField(max_length=200)
    url = models.URLField()
    state = models.CharField(max_length=6, choices=STATES)
    created_at = models.DateTimeField()
    merged_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["repo", "number"], name="uniq_pr")]
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.repo}#{self.number}"


class Document(models.Model):
    """A Google Doc a student wrote to document a PR, or a general document (weekly report,
    proposal draft) when `pull_request` is empty (D1). We store only the link: the doc stays
    in the student's Google Drive, and they must share it as "anyone with the link can view"
    so mentors can open it and the AI summary (D2) can read its text."""
    student = models.ForeignKey(Student, related_name="documents", on_delete=models.CASCADE)
    # Removing a repo deletes its PRs; their documents stay, as general documents.
    pull_request = models.ForeignKey(PullRequest, related_name="documents", null=True,
                                     blank=True, on_delete=models.SET_NULL)
    title = models.CharField(max_length=120)
    google_id = models.CharField(max_length=100)          # the <id> in docs.google.com/document/d/<id>
    added_at = models.DateTimeField(auto_now_add=True)

    # AI summary (D2), written only by `manage.py summarise_documents`. Docs can change
    # after they're linked, so we keep a hash of the text we summarised and when we read it.
    SUMMARY_OK, SUMMARY_UNREADABLE, SUMMARY_EMPTY = "ok", "unreadable", "empty"
    summary = models.TextField(blank=True)
    summary_state = models.CharField(max_length=10, blank=True, choices=[
        (SUMMARY_OK, "summarised"), (SUMMARY_UNREADABLE, "can't read the doc"),
        (SUMMARY_EMPTY, "the doc has no text")])                 # "" = not looked at yet
    summary_model = models.CharField(max_length=80, blank=True)
    summary_trimmed = models.BooleanField(default=False)     # only the start of a long doc was read
    text_sha256 = models.CharField(max_length=64, blank=True)
    text_read_at = models.DateTimeField(null=True, blank=True)    # the version the summary describes
    checked_at = models.DateTimeField(null=True, blank=True)      # last time we fetched the doc

    class Meta:
        ordering = ["-added_at"]

    def __str__(self):
        return f"{self.student}: {self.title}"

    @property
    def url(self) -> str:
        return f"https://docs.google.com/document/d/{self.google_id}/edit"



class WeeklyNote(models.Model):
    """What a student did in one week (J4). Written by the student on their member page and
    read only by them and mentors. `blocked` is no longer written (hitches are HelpRequests);
    older notes keep theirs for reading. Only the current week's
    note can be written or changed; earlier weeks are read-only. Weeks run Monday to Sunday,
    IST, so a note sits under the same week as the rest of the dashboard."""
    LIMIT = 1000                                      # characters per field
    student = models.ForeignKey(Student, related_name="notes", on_delete=models.CASCADE)
    week_of = models.DateField()                      # the week's Monday (IST)
    did = models.TextField(blank=True)
    blocked = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    # D3: a mentor marked the blocker handled; it leaves the mentor queue. Changing the
    # blocker's text clears this (web/note_views.py), so a new problem shows up again.
    handled_at = models.DateTimeField(null=True, blank=True)
    handled_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                   related_name="+", on_delete=models.SET_NULL)
    # C6: an optional link to one tagged chat, for a mentor spot-check. Seen only by the
    # student and mentors; the server never opens it. Changing the link clears "checked".
    chat_link = models.URLField(max_length=500, blank=True)
    chat_checked_at = models.DateTimeField(null=True, blank=True)
    chat_checked_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                        related_name="+", on_delete=models.SET_NULL)
    # D2: one short mentor reply, shown to the student under this note. Editing replaces it.
    REPLY_LIMIT = 1000
    reply = models.TextField(blank=True)
    replied_at = models.DateTimeField(null=True, blank=True)
    replied_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                   related_name="+", on_delete=models.SET_NULL)

    class Meta:
        ordering = ["-week_of"]
        constraints = [models.UniqueConstraint(fields=["student", "week_of"],
                                               name="one_note_per_student_week")]

    def __str__(self):
        return f"{self.student}: week of {self.week_of}"


class HelpRequest(models.Model):
    """A student asking a mentor for help with a hitch ("Request mentor help" on their member
    page). The only thing that puts "Asked for help" in the mentor queue; it stays there until
    a mentor marks it handled. Seen only by the student and mentors. One open at a time."""
    LIMIT = 1000
    student = models.ForeignKey(Student, related_name="help_requests", on_delete=models.CASCADE)
    message = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    handled_at = models.DateTimeField(null=True, blank=True)
    handled_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                   related_name="+", on_delete=models.SET_NULL)
    reply = models.TextField(blank=True)
    replied_at = models.DateTimeField(null=True, blank=True)
    replied_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                   related_name="+", on_delete=models.SET_NULL)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.student}: help, {self.created_at:%d %b %Y}"

    @property
    def is_open(self) -> bool:
        return self.handled_at is None


class Mentor(models.Model):
    """A GitHub account that may open the mentor area (A1). Added by staff in admin, keyed
    on the GitHub username so it can be set before the mentor's first sign-in. Staff
    accounts (faculty) are mentors without a row.

    `students` are the members this mentor looks after (A3). Empty means "everyone": with one
    teacher for the whole group, nobody has to link anyone for the mentor area to work."""
    github_username = models.CharField(max_length=39, unique=True,
                                       help_text="Their GitHub login, e.g. octocat. Case doesn't matter.")
    students = models.ManyToManyField(Student, related_name="mentors", blank=True,
                                      help_text="Leave empty to see everyone by default.")
    added_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["github_username"]

    def __str__(self):
        return self.github_username

    def clean(self):
        self.github_username = self.github_username.strip().lstrip("@")
        if (Mentor.objects.filter(github_username__iexact=self.github_username)
                .exclude(pk=self.pk).exists()):
            raise ValidationError({"github_username": "That account is already a mentor."})


class MentorNote(models.Model):
    """A private note a mentor keeps on a student (D1): only mentors see it, the student
    included. Deleted with the student's data; kept, unsigned, if its author leaves."""
    LIMIT = 2000
    student = models.ForeignKey(Student, related_name="mentor_notes", on_delete=models.CASCADE)
    author = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, related_name="+",
                               on_delete=models.SET_NULL)
    text = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Mentor note on {self.student}"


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


class Season(models.Model):
    """One GSoC season, set up by staff in admin. Dates are IST and inclusive."""
    name = models.CharField(max_length=60)
    starts_on = models.DateField()
    ends_on = models.DateField()

    class Meta:
        ordering = ["-starts_on"]
        constraints = [models.CheckConstraint(condition=Q(ends_on__gte=F("starts_on")),
                                              name="season_ends_after_start")]

    def __str__(self):
        return self.name

    @classmethod
    def current(cls, today):
        """The season containing `today`, else the one that started most recently
        (between seasons, the last one stays on show). None before any season starts."""
        return (cls.objects.filter(starts_on__lte=today, ends_on__gte=today).first()
                or cls.objects.filter(starts_on__lte=today).first())


class Milestone(models.Model):
    """A mark on the season track: community bonding, midterm evaluation, final…"""
    season = models.ForeignKey(Season, related_name="milestones", on_delete=models.CASCADE)
    name = models.CharField(max_length=60)
    on = models.DateField()

    class Meta:
        ordering = ["on"]

    def __str__(self):
        return f"{self.name} ({self.on})"

    def clean(self):
        if self.season_id and not self.season.starts_on <= self.on <= self.season.ends_on:
            raise ValidationError({"on": "A milestone must fall inside its season."})
