# GSoC Tracker — API Contract v1

**This file is the contract between the three teams.** Backend implements it; the
browser extension and the local companion call it. Changing it needs a PR approved
by the maintainer, because it breaks the other two teams.

---

## 1. What we track (and what we never send)

| Source key     | Collected by | What it measures |
|----------------|--------------|------------------|
| `hackatime`    | Backend (pulls via OAuth) | Editor activity in the student's registered repo |
| `chatgpt`      | Extension | Active time on chats the student tagged as GSoC |
| `claude_web`   | Extension | Same, claude.ai |
| `gemini`       | Extension | Same, gemini.google.com |
| `codex`        | Companion | Human-active time in Codex sessions inside the repo |
| `claude_code`  | Companion | Human-active time in Claude Code sessions inside the repo |
| `antigravity`  | Companion | **v1.1 — not in this week's release** |

**Never sent, by any client, ever:** message text, prompts, responses, file contents,
file paths, chat titles, raw chat/session IDs. The server rejects unknown fields
(see §3), so a client that tries to send extra data fails loudly instead of leaking it.

---

## 2. Authentication

Every student gets a personal **ingest token** on the website's *Settings → Connect*
page (DRF `TokenAuthentication`). They paste it into the extension and the companion.

```
Authorization: Token <student_token>
```

---

## 3. Endpoints

### `GET /api/v1/me/repos/`

Returns the repos the student registered. Clients use this to decide what counts.

```json
{
  "github_username": "MassGethu",
  "repos": [
    { "full_name": "learningequality/kolibri", "hackatime_project": "kolibri" }
  ]
}
```

### `POST /api/v1/ingest/`

```json
{
  "client": { "name": "companion", "version": "0.1.0" },
  "source": "codex",
  "repo": "learningequality/kolibri",
  "intervals": [
    {
      "start": "2026-12-02T09:14:05Z",
      "end":   "2026-12-02T09:31:40Z",
      "kind":  "human",
      "ref":   "3f9a…(sha256 hex)"
    }
  ]
}
```

| Field | Rule |
|-------|------|
| `client.name` | `"companion"` or `"extension"` |
| `source` | One of the source keys above, excluding `hackatime` (server-only) |
| `repo` | Must be one of the student's registered repos (upstream `owner/name`), else **422** |
| `intervals` | 1–500 items |
| `start`, `end` | ISO-8601 UTC with `Z`. `end > start`. Max length 60 min per interval. Not more than 5 min in the future, not older than 14 days |
| `kind` | `"human"` (counts toward effort) or `"agent"` (shown separately, never counted as effort). v1 clients only need to send `human` |
| `ref` | `sha256(<source>:<session or chat id>)` as hex. Lets us group intervals per session without ever seeing the real ID |
| anything else | **400** — strict schema, unknown keys rejected |

**Idempotent, and sessions may grow.** Unique key `(student, source, ref, start)`.
Clients may re-send the same intervals (the companion re-scans files every hour, the
extension uploads every 15 min). A session that was still running at the last upload
comes back with the **same `start` and a later `end`**, so on a key match the server
keeps the later end (`end = max(stored.end, new.end)`) instead of dropping it:

- key is new → stored, counted in `accepted`
- key exists, new `end` is later → `end` extended, counted in `updated`
- key exists, `end` not later → ignored, counted in `duplicates`

**Client rules.** One invalid interval rejects the whole request (400), so clients must
drop intervals older than 14 days *before* sending, and send at most 500 intervals per
request (split larger uploads into several requests).

Responses:

```
201 { "accepted": 12, "updated": 1, "duplicates": 3 }
400 { "errors": { "intervals[2].end": ["must be after start"] } }
401 not authenticated
403 { "detail": "..." }   token's account has no student profile, or consent not given (M2)
415 body isn't JSON
422 { "errors": { "repo": ["not registered for this student"] } }
```

`GET /api/v1/me/repos/` also returns **403** without a student profile or consent.
Repo names match case-insensitively (GitHub's own rule).

### `GET /api/v1/public/summary/`

**No auth.** For the club website's home-page widget. Aggregates only — never names,
usernames or per-student numbers. Cached 10 minutes. CORS allowed **only** for the club
website's origin (set in `.env` as `CLUB_SITE_ORIGIN`).

```json
{
  "window_days": 7,
  "members": 15,
  "active_members": 12,
  "total_effort_hours": 186.5,
  "prs_opened": 17,
  "prs_merged": 6,
  "orgs": [ { "name": "learningequality", "members": 3 } ],
  "updated_at": "2026-12-05T18:00:00Z"
}
```

`active_members` = students with ≥ 30 min de-duplicated effort in the window.
Hide any org with fewer than 2 members from `orgs` so nobody is identifiable.
`prs_opened` / `prs_merged` = PRs on registered repos created / merged inside the window
(from the `PullRequest` table, filled hourly by `sync_github_prs`). `orgs` is the
owner part of registered repo names, alphabetical. Response carries
`Cache-Control: public, max-age=600`. The embeddable widget is documented in
`docs/widget.md`.

---

## 4. How time is computed (everyone must use the same rule)

Implemented once in `core/intervals.py`. Clients and backend import/port it; do not
invent your own.

**Constants:** `GAP = 5 min`, `TAIL = 2 min`.

**Turning events into intervals (`sessionize`).** Given event timestamps
(Hackatime heartbeats, *user* messages in an agent session, extension ticks):
sort them; consecutive events ≤ `GAP` apart belong to one block; each block becomes
`[first_event, last_event + TAIL]`.

- **Coding agents:** use **user message timestamps only.** An agent running for 40
  minutes on one prompt is *not* 40 minutes of student effort.
- **Extension:** emit a tick every 30 s while a tagged chat is the active tab, the
  window is focused, and `chrome.idle` state is `active` (idle threshold 60 s).
- **Hackatime:** backend pulls raw heartbeats for the registered `hackatime_project`
  and sessionizes them with the same rule. Each sync re-pulls every IST day it touches
  **in full** and replaces that day's `hackatime` rows, so a session cut in half by an
  hourly sync is stored as one block, not two overlapping ones. Each run covers the day
  before the last sync through today (a first sync backfills 7 days; never more than 14),
  clips blocks at IST midnight, and uses `ref = sha256("hackatime:<project>:<YYYY-MM-DD>")`.
  Heartbeats come from `GET /api/v1/my/heartbeats` (OAuth, `read` scope); only their
  `time` and `project` are read. Our numbers will differ slightly from
  Hackatime's own dashboard — that's expected, we use one rule for all sources.

**Deduplication (`union`).** *Total effort* = the union of all `human` intervals across
all sources for that student. Claude Code running inside VS Code while ChatGPT is open
counts once. Per-source numbers are shown too, and **they do not add up to the total**
— that's correct, not a bug.

**Days** are split at midnight **Asia/Kolkata**.

---

## 5. Repo matching (companion)

Students contribute from forks, so `origin` is usually *their* fork.

1. From the session's `cwd`, walk up to the git root.
2. Read **all** remotes (`git remote -v`), normalise each to `owner/name`
   (handle `git@github.com:…`, `https://github.com/…`, trailing `.git`).
3. The session counts for registered repo `U/N` if any remote is `U/N`, **or** a remote
   is `<student github_username>/N`.
4. No match → the session is ignored locally and never sent.

---

## 6. Django data model (backend)

```python
class Student(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    github_username = models.CharField(max_length=39, unique=True)
    hackatime_access_token = EncryptedTextField(null=True, blank=True)  # django-fernet-encrypted-fields; NULL = not connected
    hackatime_last_synced = models.DateTimeField(null=True)
    consented_at = models.DateTimeField(null=True)            # set by the M2 consent page; no token until set

class TrackedRepo(models.Model):
    student = models.ForeignKey(Student, related_name="repos", on_delete=models.CASCADE)
    full_name = models.CharField(max_length=140)              # "learningequality/kolibri"
    hackatime_project = models.CharField(max_length=140)      # usually the folder name
    prs_checked_at = models.DateTimeField(null=True, blank=True)   # last successful PR sync
    class Meta:
        unique_together = [("student", "full_name")]

class PullRequest(models.Model):        # Season view: replaces B5's recent_prs JSON
    # The student's PRs on this repo, from GitHub's public search API. Upserted hourly by
    # `sync_github_prs` (up to 100 newest per repo); pages never call GitHub.
    repo = models.ForeignKey(TrackedRepo, related_name="pull_requests", on_delete=models.CASCADE)
    number = models.PositiveIntegerField()
    title = models.CharField(max_length=200)
    url = models.URLField()                                   # always https://github.com/...
    state = models.CharField(max_length=6)                    # open | merged | closed
    created_at = models.DateTimeField()
    merged_at = models.DateTimeField(null=True, blank=True)
    class Meta:
        unique_together = [("repo", "number")]

class Document(models.Model):           # D1: PR documentation PDFs
    student = models.ForeignKey(Student, related_name="documents", on_delete=models.CASCADE)
    pull_request = models.ForeignKey(PullRequest, null=True, on_delete=models.SET_NULL)  # NULL = general document
    title = models.CharField(max_length=120)
    key = models.CharField(max_length=200, unique=True)      # storage key "<student id>/<uuid>.pdf"
    size = models.PositiveIntegerField()                      # bytes, ≤ 10 MB
    pages = models.PositiveIntegerField(null=True)
    status = models.CharField(max_length=7)                   # pending (upload requested) | ready (checked)
    uploaded_at = models.DateTimeField(auto_now_add=True)

class ActivityInterval(models.Model):
    SOURCES = [(s, s) for s in ("hackatime", "chatgpt", "claude_web", "gemini",
                                "codex", "claude_code", "antigravity")]
    student = models.ForeignKey(Student, on_delete=models.CASCADE)
    repo = models.ForeignKey(TrackedRepo, on_delete=models.CASCADE)
    source = models.CharField(max_length=20, choices=SOURCES)
    kind = models.CharField(max_length=10, choices=[("human", "human"), ("agent", "agent")])
    start = models.DateTimeField(db_index=True)
    end = models.DateTimeField()
    ref = models.CharField(max_length=64)
    received_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints = [models.UniqueConstraint(
            fields=["student", "source", "ref", "start"], name="uniq_interval")]

class Season(models.Model):             # Season view: one GSoC season, set up by staff in admin
    name = models.CharField(max_length=60)                    # "GSoC 2026"
    starts_on = models.DateField()                            # IST dates, inclusive
    ends_on = models.DateField()

class Milestone(models.Model):          # marks on the season track: bonding, midterm, final…
    season = models.ForeignKey(Season, related_name="milestones", on_delete=models.CASCADE)
    name = models.CharField(max_length=60)
    on = models.DateField()
```

**Current season** = the season whose dates contain today (IST); if none does, the one that
started most recently. No season set up → the season page says so and nothing else changes.

---

## 7. Dashboard (v1)

Lives at `tracker.<club-domain>/dashboard/`, **login required**, linked from the club
website's nav. The club home page only shows the public summary widget (§3).

One table, last 7 days, **sorted alphabetically — never by hours.**

| Student | Repo | Total effort (deduped) | Editor | AI chat | Coding agents | Active days | Last active | Latest PR |
|---|---|---|---|---|---|---|---|---|

- *Latest PR* is a link pulled from GitHub's public API (author + repo). Cheap, and the
  one column that can't be faked.
- Clicking a name opens a per-student page with a 7-day bar chart split by source.
  Under it, one 24 h strip per day shows *when* (IST), one lane per source, and the
  student's 5 most recent PRs on their registered repos.
- Who can see it: signed-in members who accepted the privacy page, and staff. One
  function (`_can_view` in `web/views.py`) decides, so narrowing it later is one change.
- PRs are fetched by the hourly workflow (`sync_github_prs`) and stored on the repo row;
  page loads never call GitHub.
- Footer note on the page: *"Self-reported engagement signals, not verified
  productive hours."*

### Season view

`/dashboard/season/` shows the current season (see §6 for how it's chosen):
- the **season track**: progress, milestones and today
- one row per member, alphabetical, with one cell per season week shaded by deduplicated
  effort on a fixed scale (under 3 h, 3–8 h, 8–15 h, 15 h+), a dot on weeks with a merged
  PR, season total, active weeks (≥ 30 min) and PRs merged

Each member page gains a **Season so far** section:
- a day-by-day calendar (fixed scale: under 30 min, 30–90 min, 1.5–3 h, 3 h+)
- stacked weekly bars by source
- the last 7 days compared with the 7 before
- the season's PRs

Same rules as everywhere: human intervals only, deduplicated, IST, never ranked.

### PR documentation (D1)

Each member page has a **Documentation** card: the student's PDFs, one per PR (a new
upload for the same PR replaces the old one) plus any number of general documents
(weekly reports, proposal drafts). PRs with a document show *Documented* in the PR list.

- Who can open them: the same people who can see the dashboard (`_can_view`). Only the
  student can upload, replace or delete their own.
- Files live in a **private** Supabase Storage bucket (`docs`) on staging, and under
  `backend/media/docs/` locally. Opening one checks permission, then redirects to a
  signed link that expires after 60 s.
- Upload, in three requests (Vercel rejects bodies over 4.5 MB, so the file never passes
  through Django):

  | Step | Request | Answer |
  |---|---|---|
  | 1 | `POST /dashboard/documents/new/` with `title`, `pr` (id or empty), `size` | `{"upload": {"url", "method", "headers"}, "confirm": url}` |
  | 2 | `PUT` the file to `upload.url` | storage's answer |
  | 3 | `POST` the confirm URL | `{"redirect": member page}` once the server has read the stored file back and checked it: starts with `%PDF-`, ≤ 10 MB, opens without a password |

  Errors are `{"error": "<message for the student>"}` with status 400, 403, 502 or 503.
- *Delete my data* deletes the files first and stops (deleting nothing) if storage is down.

