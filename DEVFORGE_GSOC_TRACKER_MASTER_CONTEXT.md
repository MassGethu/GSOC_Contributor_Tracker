# DevForge GSoC Tracker — Master Context

> **Every agent (Claude Code, Codex) and every contributor reads this file before every task.**
> If anything here conflicts with a chat instruction, stop and ask the maintainer.
> Detailed contract: `docs/API.md`. Work plan: `ISSUES.md`. Workflow: `CONTRIBUTING.md`.

---

## 0. Project snapshot

| | |
|---|---|
| **What** | Engagement tracker for our college GSoC community, shown on the club's website |
| **Who uses it** | ~15 students preparing for GSoC 2027 (v1), their mentors, the faculty in charge |
| **Maintainer** | Mass (GitHub: `MassGethu`) — owns the API contract, `core/`, reviews and **all merges** |
| **Delivery** | **Sunday 6 Dec 2026** — demo to the teacher |
| **Team** | Maintainer + 4 builders: Backend ×2, Extension ×1, Companion ×1 |
| **Stack** | Django + Django REST Framework (backend/dashboard), Chrome Manifest V3 extension (JS), Python CLI companion |

### The question this answers
*"Is each student actually putting time into their GSoC repo, and how?"* — measured as
time in the editor, time in AI chats they tagged as GSoC, and their own active time in
coding agents, all scoped to their registered GSoC repo and de-duplicated.

### What it is NOT
- Not proof of productive work. Every number is a **self-reported engagement signal.**
- Not a leaderboard. Never sort or rank students by hours.
- Not a chat reader. We never collect what anyone typed or what the AI said.

---

## 1. Non-negotiable rules

1. **Only time intervals leave a student's machine.** Never message text, prompts, AI
   responses, file contents, file paths, chat titles, or raw chat/session IDs. IDs are
   sent only as `sha256("<source>:<id>")`.
2. **The server rejects unknown fields.** Strict schema. A client that sends extra data
   must fail loudly, not leak quietly.
3. **Agent time ≠ student time.** For coding agents, only **user-message timestamps**
   count. An agent working for 40 minutes on one prompt is not 40 minutes of effort.
4. **One time rule for every source** — `core/intervals.py`. Nobody writes their own
   gap/merge logic. The extension ports it to JS and must pass `core/test_vectors.json`.
5. **Sessions may grow.** Re-sending an interval with the same `(source, ref, start)`
   and a later `end` extends it on the server (`docs/API.md` §3); it is not dropped.
6. **Totals are de-duplicated.** Total effort = union of all `human` intervals across
   sources. Per-source numbers will not add up to the total; that is correct.
7. **The API contract (`docs/API.md`) is frozen.** Changes only via a maintainer-approved PR.
8. **Humans merge.** The maintainer pulls every PR branch locally and has Claude Code
   review it against §10; the maintainer approves and merges. `main` is protected.
9. **Named data is not public.** The public club website shows community aggregates
   only. Per-student rows are behind login (see §6).

---

## 2. Data sources (v1)

| Source key | Collected by | How | Status |
|---|---|---|---|
| `hackatime` | Backend | Hackatime OAuth → pull heartbeats for the student's registered `hackatime_project` → `sessionize` | **v1** |
| `chatgpt` / `claude_web` / `gemini` | Extension | Student tags a chat as GSoC; timer runs only while that tab is active, window focused, user not idle | **v1** |
| `codex` | Companion | `~/.codex/sessions/YYYY/MM/DD/rollout-*.jsonl`; first line `session_meta` holds `cwd` | **v1** |
| `claude_code` | Companion | `~/.claude/projects/<encoded-path>/<session>.jsonl`; lines carry `cwd`, `type`, `timestamp` | **v1** |
| `antigravity` | Companion | `~/.gemini/antigravity*/brain/<id>/.system_generated/logs/transcript_full.jsonl` — user-message `created_at`; folder from tool-call paths (`docs/antigravity.md`). Never the `.pb` files | **v1.1** |
| GitHub PRs | Backend | Public search API, latest PR per student, cached 1 h | **v1** (dashboard column) |

**Known limits — say these out loud to the teacher:**
- Hackatime counts active editor time, not reading on GitHub or staring at one file.
- Extension can't verify a tagged chat is really about GSoC → students share one tagged
  chat link per week for mentor spot-checks.
- Anything running on the student's own machine can be faked by a determined student.
  The *Latest PR* column is the one signal that can't be.

---

## 3. Architecture

```
 Student's laptop                                Server (Django + DRF)                 Club website
┌──────────────────────┐   POST /api/v1/ingest/  ┌──────────────────────────┐
│ Chrome extension     │ ──────────────────────▶ │ Ingest (strict schema,   │
│  tagged-chat timer   │                         │   idempotent)            │
├──────────────────────┤                         │ ActivityInterval table   │   GET /api/v1/public/summary/
│ Companion CLI        │ ──────────────────────▶ │                          │ ──────────────────────────▶ Home-page widget
│  Codex, Claude Code  │   (hourly, --dry-run)   │ sync_hackatime (hourly)  │                              (aggregates only)
└──────────────────────┘                         │   ◀── Hackatime OAuth    │
                                                 │ GitHub latest-PR cache   │   tracker.<club-domain>/
                                                 │ Dashboard (login)        │ ◀────── nav link ─────────  "GSoC Tracker" menu item
                                                 └──────────────────────────┘
```

### Repo layout
```
DEVFORGE_GSOC_TRACKER_MASTER_CONTEXT.md   ← this file
CLAUDE.md / AGENTS.md                     ← one line each: "Read the master context first"
docs/API.md                               ← the contract
core/intervals.py                         ← shared time logic (done, tested)
pyproject.toml                            ← installs core + companion together (pipx from repo root)
tests/
backend/      Django project               (B1–B6, M2)
extension/    Chrome MV3                   (E1–E4)
companion/    Python CLI                   (C1–C4)
fixtures/     sanitised real session files (C1)
scripts/create_issues.py
```

---

## 4. Time logic (summary of `core/intervals.py`)

- `GAP = 5 min`, `TAIL = 2 min`, `MAX_INTERVAL = 60 min`, days split at midnight **IST**.
- `sessionize(events)` → events ≤ GAP apart form a block `[first, last + TAIL]`.
- `union(intervals)` → merge overlaps/touching. Use for every total.
- `split_long(intervals)` → enforce the 60-min API limit.
- `daily_totals(intervals)` → de-duplicated time per IST day.
- Extension ticks every 30 s (Chrome's minimum alarm period) while active; idle threshold 60 s.

Status: **done, 50 tests passing** (18 in `tests/test_intervals.py`, 32 shared cases in
`core/test_vectors.json` that the JS port must also pass). Add a vector if you find an edge case; don't
change GAP/TAIL without the maintainer.

---

## 5. API (summary — full rules in `docs/API.md`)

| Method | Path | Auth | Purpose |
|---|---|---|---|
| `GET` | `/api/v1/me/repos/` | Token | Clients learn which repos count |
| `POST` | `/api/v1/ingest/` | Token | Clients upload intervals |
| `GET` | `/api/v1/public/summary/` | None (CORS: club site only) | Aggregates for the club website widget |
| — | `/dashboard/` | Login (Django session) | Named table + per-student pages |

Repo matching (companion): walk `cwd` up to git root → read **all** remotes → match if
any remote is the registered upstream `owner/name`, or `<student github_username>/name`
(students work from forks). No match → ignored locally, never sent.

---

## 6. Dashboard on the club website

Two layers, because named hours shouldn't be on the public internet.

**Public layer — on the club's home page.** A small widget fed by
`GET /api/v1/public/summary/` (cached 10 min, CORS allowed only for the club domain):
active members this week, total community effort, PRs opened/merged, students per
organisation. No names.

**Members layer — `tracker.<club-domain>/dashboard/` (Django, login required),** linked
from the club site's nav as "GSoC Tracker". Visible to logged-in club members, mentors
and faculty:

| Student | Repo | Total effort (deduped, 7 d) | Editor | AI chat | Coding agents | Active days | Last active | Latest PR |
|---|---|---|---|---|---|---|---|---|

- Sorted **alphabetically**, never by hours.
- Click a name → 7-day stacked bar chart by source, list of PRs.
- Footer: *"Self-reported engagement signals, not verified productive hours."*

**Why not build the named table inside the club site directly:** it would need the
club site to share login/sessions with Django across domains (CORS + cookies + auth),
which is the part that turns "easy" into two lost days. A subdomain + nav link gets the
same result for students with zero auth plumbing. Revisit after v1 if the club site is
itself Django.

---

## 7. Data model (backend)

`Student(user, github_username, hackatime_access_token [encrypted], hackatime_last_synced, consented_at)`
`TrackedRepo(student, full_name, hackatime_project)` — unique `(student, full_name)`
`ActivityInterval(student, repo, source, kind, start, end, ref, received_at)` — unique `(student, source, ref, start)`
`PullRequest(repo, number, title, url, state, created_at, merged_at)` — unique `(repo, number)`
`Document(student, pull_request?, title, google_id, added_at)` — PR documentation as Google Doc links (D1)
`WeeklyNote(student, week_of, did, blocked)` — what I did, what blocked me; only the current IST week is editable (J4)

Full field definitions: `docs/API.md` §6.

---

## 8. Team & agent split

| Lane | Owner | Folder | Issues |
|---|---|---|---|
| Maintainer | Mass | `docs/`, `core/`, CI, privacy page | M1, M2, P1 |
| Backend A | — | `backend/` (models, ingest, onboarding) | B1, B2, B3 |
| Backend B | — | `backend/` (Hackatime, dashboard, public summary) | B4, B5, B6 |
| Extension | — | `extension/` | E1–E4 |
| Companion | — | `companion/`, `fixtures/` | C1–C4 |

**Agents (Claude Code / Codex) working for a builder:**
- Stay inside your lane's folder. Touching another lane's folder = stop and ask.
- Never edit `docs/API.md` or `core/intervals.py` unless the issue says so.
- One issue per branch: `<issue-id>-<short-name>`. One branch per git worktree if
  running several agents in parallel.
- Before opening a PR: run `pytest`; for extension/companion, paste a sample payload.

---

## 9. Schedule

| Day | Goal | Gate to pass |
|---|---|---|
| **Mon 30** | Kit pushed, `main` protected, CI, issues filed and assigned | Test PR shows CI, can't merge without approval |
| **Tue 1** | B1, E1, C1 done; B2 underway | Models in admin; extension loads; fixtures committed |
| **Wed 2** | Staging URL live with ingest; E2, C2, B3, M2 | `curl` to staging ingest returns 201 |
| **Thu 3** | B4, B5, E3, C3 | Real intervals from all three sources visible in admin |
| **Fri 4** | Integration, B6, E4, C4 | Maintainer's own laptop shows up correctly on the dashboard |
| **Sat 5** | Pilot 3 students AM, all 15 PM | 15 rows, ≥2 sources each |
| **Sun 6** | Freeze, demo | — |

**If behind on Thursday, cut in this order:** Gemini support → per-student chart →
Latest PR column → public widget. **Never cut:** strict ingest validation, dedup,
`--dry-run`, privacy page.

**Out of v1 (do not start):** agent-runtime display, Chrome Web
Store listing, proposal review, blocker board, heatmaps, notifications, rankings.

---

## 10. Instructions for the AI reviewer (Claude Code, run locally by the maintainer)

There is no review bot on GitHub. The maintainer checks out a PR branch locally and
asks Claude Code to review it against this checklist. Report findings to the maintainer
(who relays them on the PR). You do **not** approve, merge or post to GitHub.

1. **Privacy (blocker):** does any code in `extension/` or `companion/` send, log, or
   store anything beyond `docs/API.md` §3 fields? Look for: reading message content,
   DOM scraping, content scripts, file paths in payloads, unhashed IDs, new network
   calls to any host other than our server.
2. **Contract:** request/response shapes and status codes match `docs/API.md` exactly.
3. **Time logic:** uses `core/intervals.py` (or the JS port with the same tests); no
   home-grown gap/merge code; agents use user-message timestamps only.
4. **Lane:** PR only touches its lane's folder.
5. **Tests:** new behaviour has tests; parsers tested against `fixtures/`.
6. **Secrets:** no tokens, client secrets or `.env` contents committed.
7. **Teaching tone:** contributors are first-years preparing for GSoC. Explain *why*
   something is a problem and link the rule in this file.

---

## 11. Definition of done (v1)

- [ ] A new student goes from sign-in to holding a token in < 2 minutes, after consent
- [ ] Hackatime activity on the registered repo appears within an hour
- [ ] 10 min on a tagged chat ≈ 10–12 min on the server; untagged chat = 0
- [ ] Codex and Claude Code sessions in the repo (incl. forks) counted; others ignored
- [ ] An agent-heavy session counts only the student's message activity
- [ ] Overlapping sources counted once in the total
- [ ] `gsoc-tracker sync --dry-run` prints exactly what would be sent
- [ ] Server rejects unknown fields, unregistered repos, bad intervals (tests prove it)
- [ ] Named dashboard requires login; public widget shows aggregates only
- [ ] "Delete my data" works
- [ ] 15 students onboarded with real data from ≥2 sources each

---

## 12. Open questions (maintainer to resolve)

| # | Question | Blocks |
|---|---|---|
| 1 | What is the club website built with, and who deploys it? Can we get a `tracker.` subdomain? **Partly answered:** TypeScript, so B6's widget can be a TS component there (API unchanged). Still need: framework, where it's hosted, who controls DNS. | B6, M1 |
| 2 | ~~Who may see the named dashboard?~~ **Decided 2 Dec:** stays visible to consented members; the mentor area is mentors only. | — |
| 3 | ~~Where do we host Django?~~ **Decided 1 Dec:** Vercel Hobby + Supabase + GitHub Actions (see decision log, `backend/DEPLOY.md`). | — |
| 4 | Is "DevForge" the name to use publicly on the site and the extension? | E4, M2 |
| 5 | Who are the 4 builders, and which lane does each take? | Mon night |

---

## 13. Decision log

| Date | Decision | Why |
|---|---|---|
| 30 Nov | Track Hackatime, tagged AI chats, coding agents (must-haves, promised to faculty) | Teacher commitment |
| 30 Nov | Tag chats by URL; never read chat content | Privacy, adoption, no breakage when AI sites change their UI |
| 30 Nov | Count only user-message time for agents | Agent runtime isn't student effort |
| 30 Nov | Single shared time logic + union for totals | Prevents double counting across sources |
| 30 Nov | Antigravity deferred to v1.1 | Undocumented format; deadline risk |
| 30 Nov | Extension shipped as load-unpacked this week | Web Store review won't finish in time |
| 30 Nov | Claude Code reviews, maintainer merges | Companion/extension run on students' machines |
| 30 Nov | Public widget = aggregates; named table behind login on a subdomain | Privacy + avoids cross-domain auth work |
| 1 Dec | No Claude GitHub app; maintainer pulls PR branches and reviews locally with Claude Code | Simpler setup, maintainer stays in the loop on every review |
| 1 Dec | Stay on Django for v1; revisit TypeScript / Cloudflare after the demo | Skeleton is merged; rewriting admin, auth and validation costs days we don't have. API.md is unchanged either way |
| 1 Dec | Extension uploads every 15 min, not 5 | Fewer requests against free-tier hosting; totals unaffected |
| 1 Dec | Staging on Vercel Hobby (Django, Mumbai `bom1`) + Supabase free Postgres (Mumbai) + GitHub Actions for migrations and the hourly Hackatime sync; Railway is the paid fallback | Free; Vercel's free cron is daily only, so the hourly job runs in Actions. Supabase over Neon: no compute-hours cap (the risk at ~40 students) and a Mumbai region. Cloudflare can't host Django — DNS/caching only |
| 2 Dec | v2 begins: PR documentation PDFs (D1) and AI summaries for mentors (D2), then the member journey (J1–J4); issues #39–#44 | The teacher wants every PR documented; the data for a student's whole journey is already stored but not shown |
| 2 Dec | Documentation is a link to the student's Google Doc (shared “anyone with the link”), not an uploaded PDF | Easiest for students, no storage limits or costs, and the server can read a shared doc's text for D2 without any Google sign-in. Trade-off: docs can change after review, so D2 records when it read them |
| 3 Dec | AI summaries (D2) use Groq's free tier (`openai/gpt-oss-20b`), run from GitHub Actions every 15 min, re-summarise only when a doc's text changes, and say which version they describe | Free; no Vercel time limits; the free tier (8K tokens/min, 200K/day) covers ~40 docs a day if we skip unchanged ones. Docs are editable, so a summary must name its version |
| 2 Dec | Mentors are staff accounts plus GitHub accounts listed in admin; `/dashboard/mentor/` is mentors only; a mentor with no linked students sees everyone | One teacher mentors the whole group this year; links matter only once seniors mentor juniors, so they must never be a required chore |
| 2 Dec | Mentor dashboard ranks a needs-attention queue by reason (blocked > quiet > effort down vs their own usual > no PR), never by hours; private mentor notes and handled blockers are mentors-only and deleted with the student's data | Mentors need "who needs me" in under a minute from data we already have; comparing a student only with themselves keeps it out of leaderboard territory |
| 2 Dec | Mentor dashboard Phase 2: the season view doubles as the cohort heatmap (B3); milestone progress (B5) pushed to later; PR review status (C3) deferred until after the pilot | Reuse beats a second heatmap; B5 has no per-student data to stand on; C3 costs extra GitHub calls we can size only with real open-PR counts |
| 4 Dec | Antigravity parser built (v1.1) from the spike's transcript route, in its own PR, after the teacher's demo (done 4 Dec, approved) | Same job as the Claude Code parser; synthetic fixtures and fail-closed rules keep the risk inside `companion/` |
| 4 Dec | Hitches move out of weekly notes into **Request mentor help** (its own message, one open at a time, tops the mentor queue until handled); weekly notes and help requests are seen only by the student and mentors; the Journey becomes a numbered horizontal line | The maintainer's dashboard sketch: notes are a quiet diary a mentor may reply to, help is an explicit ask; students ask more freely when classmates can't read it |
