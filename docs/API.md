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

class Document(models.Model):           # D1: PR documentation as Google Doc links
    student = models.ForeignKey(Student, related_name="documents", on_delete=models.CASCADE)
    pull_request = models.ForeignKey(PullRequest, null=True, on_delete=models.SET_NULL)  # NULL = general document
    title = models.CharField(max_length=120)
    google_id = models.CharField(max_length=100)   # docs.google.com/document/d/<google_id>; we rebuild the URL
    added_at = models.DateTimeField(auto_now_add=True)
    # D2 AI summary, written only by `manage.py summarise_documents`:
    summary = models.TextField(blank=True)
    summary_state = models.CharField(max_length=10, blank=True)   # "" (not yet) | ok | unreadable | empty
    summary_model = models.CharField(max_length=80, blank=True)
    summary_trimmed = models.BooleanField(default=False)          # only the start of a long doc was read
    text_sha256 = models.CharField(max_length=64, blank=True)     # of the text summarised
    text_read_at = models.DateTimeField(null=True)                # the version the summary describes
    checked_at = models.DateTimeField(null=True)                  # last fetch from Google

class WeeklyNote(models.Model):         # J4: what I did; the student and mentors only
    student = models.ForeignKey(Student, related_name="notes", on_delete=models.CASCADE)
    week_of = models.DateField()        # the week's Monday (IST); unique with student
    did = models.TextField(blank=True)          # at most 1000 characters
    blocked = models.TextField(blank=True)      # no longer written (hitches are HelpRequests); old notes keep it
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    handled_at = models.DateTimeField(null=True)                      # D3 on old blockers, read-only now
    handled_by = models.ForeignKey(User, null=True, on_delete=models.SET_NULL)
    chat_link = models.URLField(max_length=500, blank=True)           # C6: optional, never opened
    chat_checked_at = models.DateTimeField(null=True)
    chat_checked_by = models.ForeignKey(User, null=True, on_delete=models.SET_NULL)
    reply = models.TextField(blank=True)                              # D2: at most 1000 characters
    replied_at = models.DateTimeField(null=True)
    replied_by = models.ForeignKey(User, null=True, on_delete=models.SET_NULL)

class HelpRequest(models.Model):        # "Request mentor help": the student and mentors only
    student = models.ForeignKey(Student, related_name="help_requests", on_delete=models.CASCADE)
    message = models.TextField()        # 1–1000 characters
    created_at = models.DateTimeField(auto_now_add=True)
    handled_at = models.DateTimeField(null=True)                      # open until a mentor handles it
    handled_by = models.ForeignKey(User, null=True, on_delete=models.SET_NULL)
    reply = models.TextField(blank=True)                              # at most 1000 characters
    replied_at = models.DateTimeField(null=True)
    replied_by = models.ForeignKey(User, null=True, on_delete=models.SET_NULL)

class MentorNote(models.Model):         # D1: private, mentors only
    student = models.ForeignKey(Student, related_name="mentor_notes", on_delete=models.CASCADE)
    author = models.ForeignKey(User, null=True, on_delete=models.SET_NULL)
    text = models.TextField()           # at most 2000 characters
    created_at = models.DateTimeField(auto_now_add=True)

class Mentor(models.Model):             # A1/A3: who may open /dashboard/mentor/, set in admin
    github_username = models.CharField(max_length=39, unique=True)   # matched case-insensitively
    students = models.ManyToManyField(Student, related_name="mentors", blank=True)  # empty = everyone
    added_at = models.DateTimeField(auto_now_add=True)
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
- Who can see it: signed-in members who accepted the privacy page, and mentors (open
  question 2, decided 2 Dec: it stays visible to students). One function (`_can_view` in
  `web/views.py`) decides, so narrowing it later is one change.
- **My page:** a student's own member page is where they write: weekly notes, *Request mentor
  help*, documentation links and the optional chat link. On your own page these are forms;
  everyone else sees the same page read-only, except weekly notes and help requests, which
  only the student and mentors see. The nav
  shows **My page** to every student who accepted the privacy page, `/dashboard/start/` lands a
  set-up student there, and the members table marks your own row *You*.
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

**As the mentor cohort heatmap (B3).** Each past week cell links to that member's page for
those 7 days (`/dashboard/students/<name>/?week=<week's first day>#days`, J2) and carries an
`aria-label` with the week's dates, total and merged PRs, so the value never depends on colour
alone. Future weeks are not links. Mentors with linked students get the *My students /
Everyone* switch here too (`?season=<id>&all=1`); students and mentors with nobody linked
see everyone. Season weeks run from the season's first day, so they line up with milestones.

### Weekly notes (J4)

Each member page has a **Weekly notes** card, shown **only to the student and mentors**
(changed 4 Dec; before, every member could read them). On your own page, this week's note is a
form with one box, *What I did* (1000 characters). `POST /dashboard/notes/save/` always writes
the **current** IST week (Monday–Sunday) for the signed-in student, so earlier weeks are
read-only by construction; saving it empty (and no chat link) removes this week's note. A
`blocked` field in the request is ignored; notes written before 4 Dec keep their *Blocked* text
for reading. Notes never put anyone in the mentor queue. Stored as typed, shown escaped, and
deleted with *Delete my data*.

- **Chat link (C6):** optional `chat_link`, an `http(s)` URL of at most 500 characters (anything
  else is refused with a message). Shown only to the student and mentors; the server never
  opens it. Changing it clears a mentor's *checked*. A missing link is never flagged.
- **Mentor reply (D2):** shown under its note only to the student and mentors, with who replied
  and when. Optional for mentors. No notification.

### Request mentor help

Beside Weekly notes (first on screens under 900 px) is a **Mentor help** card, shown only to the
student and mentors. The student presses *Request mentor help*, writes the hitch and sends it:
`POST /dashboard/help/` with `message` (1–1000 characters, stored as typed, shown escaped). One
open request at a time; a second is refused with a message until a mentor handles the first or
the student takes it back with `POST /dashboard/help/<id>/withdraw/` (own, open requests only;
404 otherwise). An open request tops the mentor queue (*Asked for help*, below) until a mentor
marks it handled. The card lists the latest 6 requests with their status (*Waiting for a
mentor*, *Answered*, *Handled*) and any reply. Deleted with *Delete my data*.

### PR documentation (D1)

Each member page has a **Documentation** card: links to the student's Google Docs, one per
PR (adding another link for the same PR replaces it) plus any number of general documents
(weekly reports, proposal drafts). PRs with a document show *Documented* in the PR list.

- Only the student adds or removes their links (`POST /dashboard/documents/add/` with
  `pr` (id or empty), `title`, `link`; `POST /dashboard/documents/<id>/delete/`). Everyone
  who can see the dashboard (`_can_view`) sees them.
- Accepted: `docs.google.com/document/d/<id>/…` links only. Drive files, “Publish to the
  web” links, Sheets and Slides are refused with a message saying what to do. We keep the
  id and rebuild the URL, so a stored link can only point at Google Docs.
- When a link is added, the server fetches `…/document/d/<id>/export?format=txt` without
  signing in. It must answer `200 text/plain`, i.e. the doc is shared as “anyone with the
  link can view”; otherwise the student is told how to share it. That text is also what
  the AI summary (D2) will read.
- With `Accept: application/json` the add endpoint answers `{"redirect": ...}` or
  `{"error": "<message for the student>"}` (400) instead of redirecting.
- *Delete my data* removes the links; the docs stay in the student's Drive.

### Mentors (A1–A3)

- **Who is a mentor** (`web/roles.py`): any staff account (faculty, admins), plus each GitHub
  account listed under *Mentors* in Django admin. Sign-in stays GitHub; the match is on the
  GitHub login, case-insensitive, so a mentor can be added before their first sign-in.
  Mentors don't need to accept the student privacy page to use the mentor area.
- **Mentors only:** every page under `/dashboard/mentor/` answers **403** to anyone else,
  students included. The nav shows *Mentor* only to mentors.
- **Assigned students:** a Mentor row may list students. With some listed, mentor pages
  show *My students* by default and `?all=1` shows everyone; with none listed (and for staff
  without a row) they show everyone and there is no switch.
- `/dashboard/start/` sends a mentor who isn't also a set-up student to the mentor area.

### Mentor dashboard (B1, B2, C1, C2, D1, D3)

Mentors only (see above). Built only from data we already store (`web/mentor.py`); nothing
new is asked of students. A *week* here is 7 IST days ending today, the members table's
window, so a Monday morning doesn't read as a drop.

**`/dashboard/mentor/`: who needs you.** One ranked list, then the cohort table.

| Reason | When | Weight |
|---|---|---|
| **Asked for help** | an open help request, however old, until a mentor marks it handled. *Asked again* when it echoes one of their earlier requests | 8 (+1 again) |
| **Quiet** | no human activity for 7 days or more, or none yet | 4 |
| **Effort down** | last 7 days under half their own usual week (median of the 3 weeks before), when that usual week is at least 2 h. Never shown with *Quiet* | 2 |
| **No PR in 3 weeks** | no PR opened in 21 days, once they joined 21+ days ago | 1 |

The queue is sorted by the sum of weights, ties alphabetical: by need, never by hours. Each
student is compared only with their own weeks. With nobody in it, the page says *Nobody needs
you this week.* New documentation from the last 7 days (with its AI summary) follows.

The **cohort table** is alphabetical: last 7 days and the 7 before (deduplicated human time),
a trend arrow (±25 %), six weekly bars scaled to that student's own best week, last active,
PRs open · merged, and this week's note (none / written).

**`/dashboard/mentor/students/<username>/`: the student file.** Any mentor, any consented
student (404 otherwise). Reasons, six weekly totals, the last 7 days by source (`web/dashboard.py`),
private notes, every help request newest first with repeats marked *Again, like <date>* (two
shared keywords after light stemming, or every keyword of a short request), every weekly note,
PRs with their documentation and AI summaries, and the journey (`web/journey.py`).

**Mark a help request handled (D3).** `POST /dashboard/mentor/help/<id>/` with
`action=handled` (default) or `action=reopen`, optional same-host `next`. Sets or clears
`handled_at` / `handled_by`; a handled request leaves the queue. (The old
`/dashboard/mentor/blockers/<note_id>/` route is gone.)

**Reply to a help request.** `POST /dashboard/mentor/help/<id>/reply/` with `reply` (at most
1000 characters; empty removes it) and `handled=yes` to also mark it handled. The form ticks
*Also mark it handled* by default while the request is open. One reply per request: saving
replaces it and records who and when. The student sees it on their page.

**Reply to a weekly note (D2).** `POST /dashboard/mentor/weekly-notes/<note_id>/reply/` with
`reply` (at most 1000 characters; empty removes the reply). One reply per note: saving replaces
it and records who and when. Doesn't touch the note's `updated_at`.

**Chat spot-check (C6).** `POST /dashboard/mentor/weekly-notes/<note_id>/chat/` with
`action=checked` (default) or `action=uncheck`; 404 when the note has no link. Records who and when.

**Private mentor notes (D1).** `POST /dashboard/mentor/students/<username>/notes/add/` with
`text` (1–2000 characters, stored as typed, shown escaped);
`POST /dashboard/mentor/notes/<id>/delete/` by its author or staff. Only mentors see them,
the student included. *Delete my data* deletes the notes about you; a mentor who deletes their
own account leaves their notes in place, unsigned. Both are on the privacy page.

### AI summaries of documentation (D2)

Under each linked doc, the member page shows a short **AI summary** for mentors: what the
PR does, the changes, how it was tested, open questions. It is labelled as AI and says which
version of the doc it describes ("of the version from 3 Dec, 10:00").

- Written by `manage.py summarise_documents`, run by `.github/workflows/summaries.yml`
  every 15 minutes. Pages never call the AI provider.
- Each run takes up to 8 due documents: never summarised first, then any not checked for
  24 hours. It fetches the doc's text (first 16,000 characters) and calls the AI only if the
  text's SHA-256 changed. It stops at the provider's rate limit; the next run carries on.
- A doc that stops being readable keeps its old summary, marked out of date. An empty doc
  gets no summary. The doc text is treated as untrusted input: the prompt says to describe
  it and never follow instructions in it, and the summary is rendered escaped.
- Provider: Groq (`GROQ_API_KEY`, model `GROQ_MODEL`, default `openai/gpt-oss-20b`). With no
  key the command says so and does nothing; pages show "No AI summary yet."

### Past seasons and all time (J3)

The season view (`/dashboard/season/`) opens with the current season. A row of links above
it lists every season, newest first, then **All time**:

| URL | Shows |
|---|---|
| `?season=<id>` | that season, week by week (an unknown id shows the current one) |
| `?season=all` | every member's whole history: total, editor / AI chat / agents, active weeks, PRs opened and merged, first activity |

Member pages follow the same `?season=<id>` link for their *Season so far* card and always
have an **All time** card (`web/lifetime.py`). All-time totals are the union of every human
interval, never the sum per source. An active week is a calendar week (Monday–Sunday, IST)
with 30 min or more, counted out of the weeks since the member's first activity.

### Journey (J1)

Each member page has a **Journey** card: the firsts of their season in date order (IST days),
numbered 1, 2, 3…, then *Today*, then the season marks still ahead (unnumbered, on a dashed
line). From 641 px wide it is a horizontal line with labels alternating above and below; when
the steps don't fit it scrolls sideways inside the card and opens with *Today* in view. On
phones it is a vertical list. Built from stored data only
(`web/journey.py`), a handful of aggregate queries:

| Event | From |
|---|---|
| Joined the tracker | `Student.consented_at` |
| First editor / AI chat / coding-agent time | earliest **human** interval per source group |
| First pull request, first merged pull request | `PullRequest.created_at` / `merged_at` (links to the PR) |
| First documentation | `Document.added_at` (links to the doc) |
| Season began, milestones, season ends | the current `Season` and its `Milestone`s |


### Browsing past days (J2)

The member page's day-by-day section defaults to the last 7 days. Plain GET parameters pick
another stretch, so any view can be shared as a link (`web/periods.py`):

| URL | Shows |
|---|---|
| `/dashboard/students/<login>/` | the last 7 IST days, today included |
| `?week=2026-11-16` | the 7 days starting that date |
| `?month=2026-11` | that calendar month (the current month stops at today) |

The page has ← / → steps, a *7 days | Month* toggle and a date picker. Totals use the same
deduplicating build as the dashboard, so a past week matches what the dashboard showed for
it. A week that reaches today, an unreadable value or a date before 2020 falls back to the
default; a future month shows the current one.
