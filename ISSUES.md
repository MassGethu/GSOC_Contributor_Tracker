# v1 Issues — delivery Sunday 6 Dec

Team assumption: **maintainer + 4 builders** (2 backend, 1 extension, 1 companion).
Each `## [ID]` block becomes one GitHub issue via `scripts/create_issues.py`.
`labels:` is the issue's labels; `day:` is the target day.

Schedule at a glance:

| Day | Goal |
|---|---|
| Mon 30 (tonight) | Maintainer: repo, CI, contract merged, issues filed, team assigned |
| Tue 1 – Thu 3 | Three teams build in parallel against the contract |
| Fri 4 | Integration: extension + companion talk to the real backend on a staging URL |
| Sat 5 | Pilot with 3 students in the morning, all 15 by evening, fix bugs |
| Sun 6 | Freeze, demo to teacher |

Cut from v1 (do **not** start these): Antigravity parser, agent-runtime display,
Chrome Web Store listing, proposal review, blocker board, heatmaps, notifications.

---

## [M1] Repo setup, CI and branch protection
labels: maintainer, infra
day: Mon

- Push this kit, Django project skeleton, `.gitignore` (incl. `.env`), `requirements.txt`.
- GitHub Actions: run `pytest` on every PR.
- Protect `main`: require PR, passing CI, 1 approval; no force pushes.
- Deploy the Django skeleton to staging (Vercel + Supabase + GitHub Actions; steps in
  `backend/DEPLOY.md`) so clients have a real server to hit from Wednesday.

**Done when:** a test PR shows CI and can't be merged without approval.

## [M2] Privacy & consent page
labels: maintainer, frontend
day: Wed

A page linked from onboarding that lists exactly what each client sends (copy from
API.md §1) and what it never sends, plus how to disconnect and delete your data.
Students tick "I understand" before getting an ingest token.

**Done when:** token page is unreachable without consent; a "Delete my data" button removes all of a student's intervals.

## [B1] Django models, admin and migrations
labels: backend
day: Tue

Implement `Student`, `TrackedRepo`, `ActivityInterval` exactly as API.md §6.
Register all three in Django admin with useful `list_display` / filters.

**Done when:** migrations run clean; maintainer can create a student + repo in admin.

## [B2] Ingest endpoint with strict validation
labels: backend
day: Tue–Wed

`POST /api/v1/ingest/` and `GET /api/v1/me/repos/` per API.md §3 using DRF +
TokenAuthentication.

- Reject unknown keys anywhere in the payload (400).
- Validate every rule in the §3 table (repo registered → else 422).
- Idempotent per API.md §3: same `(student, source, ref, start)` with a later `end`
  extends the stored row (`updated`); otherwise it's a `duplicate`. Never stored twice.
  Test the growing-session case explicitly — without it, running sessions lose time.
- Intervals over 60 min are rejected (400), per the §3 table — clients split them with
  `split_long` before sending.

**Done when:** one test per rule in the §3 table, all passing.

## [B3] Student onboarding: GitHub login, repo registration, token page
labels: backend, frontend
day: Wed

- Sign in with GitHub (`django-allauth`) → creates `Student` with `github_username`.
- Form to register upstream repo (`owner/name`) + Hackatime project name (default: repo name).
- Settings page showing the ingest token (after M2 consent) with a "regenerate" button.

**Done when:** a new student can go from zero to holding a token in under 2 minutes.

## [B4] Hackatime OAuth connect + hourly sync
labels: backend
day: Wed–Thu

- Register an OAuth app on Hackatime; "Connect Hackatime" button on settings.
- Store the access token encrypted.
- Management command `sync_hackatime`: for each connected student, pull heartbeats
  for every IST day since `hackatime_last_synced` (re-pull each day **in full**) for
  their registered project(s), run `core.intervals.sessionize`, and **replace** that
  day's `source="hackatime"` rows (`kind="human"`) in one transaction (API.md §4).
  Use `ref = sha256("hackatime:<project>:<YYYY-MM-DD>")`.
- Schedule hourly (cron on the host, or a simple scheduler).
- Check the OpenAPI spec at `hackatime.hackclub.com/openapi.json` for which
  heartbeat endpoint an OAuth token can access.

**Done when:** your own Hackatime activity on a test repo shows up in admin within the hour.

## [B5] Dashboard table + student page
labels: backend, frontend
day: Thu–Fri

Per API.md §7. Totals use `core.intervals.union` across sources (last 7 days, IST).
Sorted alphabetically. "Latest PR" from GitHub's public search API
(`author:<username> repo:<full_name> type:pr`), cached for an hour.
Footer: *"Self-reported engagement signals, not verified productive hours."*

**Done when:** with seeded test data, per-source columns are right and the total is less than or equal to their sum.

## [B6] Club website integration: public summary + nav link
labels: backend, frontend
day: Fri

- `GET /api/v1/public/summary/` per API.md §3: aggregates only, 10-min cache,
  CORS restricted to `CLUB_SITE_ORIGIN`, orgs with < 2 members hidden.
- A small embeddable widget for the club home page (plain HTML + `fetch`, no
  framework) showing active members, total effort, PRs, students per org.
- Add a "GSoC Tracker" nav item on the club site pointing to `tracker.<club-domain>/dashboard/`.
- Coordinate with whoever deploys the club site (master context §12, Q1).

**Done when:** the club home page shows live community numbers with no names; the nav link leads to the login-protected dashboard.

## [E1] Extension skeleton (Manifest V3) + settings
labels: extension
day: Tue

- MV3 manifest; permissions: `tabs`, `idle`, `alarms`, `storage`; host permissions
  only for chatgpt.com, claude.ai, gemini.google.com and our server.
- Options page: server URL + ingest token, "Test connection" calls `/me/repos/`.

**Done when:** loads unpacked in Chrome and shows the student's registered repos.

## [E2] "Mark as GSoC chat" popup
labels: extension
day: Wed

- Detect platform + chat ID from the active tab URL
  (`chatgpt.com/c/<id>`, `claude.ai/chat/<id>`, `gemini.google.com/app/<id>`).
- Popup button to tag/untag the chat and pick which registered repo it's for.
- Store tags in `chrome.storage.local` only. **No DOM reading. No content scripts.**

**Done when:** tagging survives a browser restart; untagged chats are never timed.

## [E3] Idle-aware timer + batched upload
labels: extension
day: Wed–Thu

- `chrome.alarms` every 30 s: if active tab is a tagged chat AND window focused AND
  `chrome.idle.queryState(60)` is `"active"` → record a tick.
- Port `sessionize`, `union` and `split_long` to JS. The port must pass every case in
  `core/test_vectors.json` (the same file the Python tests run), e.g. with `node --test`.
- Every 15 min, upload pending intervals; keep them on failure and retry. (15, not 5:
  fewer requests against our free-tier hosting, and less battery/network use.
  Totals are unaffected — growing intervals are extended on the server.)
- `ref = sha256("<source>:<chat id>")` via `crypto.subtle`.

**Done when:** 10 minutes on a tagged chat ≈ 10–12 min on the server; 10 minutes on an untagged chat = 0.

## [E4] Distribution without the Web Store
labels: extension, docs
day: Fri

Web Store review won't finish this week. Ship a zip + a 6-step "Load unpacked"
guide with screenshots (chrome://extensions → Developer mode → Load unpacked).

**Done when:** someone who's never seen it installs it from the guide alone.

## [C1] Capture sanitised fixtures
labels: companion
day: Tue

Record one real Codex session and one real Claude Code session in a test repo
(including a fork setup with `origin` + `upstream`). Redact all content per
CONTRIBUTING.md, keep structure + timestamps. Commit to `fixtures/`.
Codex: `~/.codex/sessions/YYYY/MM/DD/rollout-*.jsonl` (first line `session_meta` has `cwd`).
Claude Code: `~/.claude/projects/<encoded-path>/<session>.jsonl` (lines carry `cwd`, `type`, `timestamp`).
Write down any format surprises in `docs/formats.md`.

**Done when:** fixtures are in the repo and contain no real content.

## [C2] Codex + Claude Code parsers
labels: companion
day: Wed

For each session file: get `cwd`, extract **user-message timestamps only**, run
`sessionize`, produce `(ref, intervals)`. Skip malformed lines instead of crashing
(formats change between versions).

**Done when:** fixture tests pass for both; an agent-heavy session yields only a few minutes.

## [C3] Repo matcher, incremental scan, uploader, `--dry-run`
labels: companion
day: Thu

- Match sessions to registered repos per API.md §5 (all remotes, forks).
- State file `~/.gsoc-tracker/state.json` remembering processed file offsets/mtimes.
  Re-sessionize a whole session file when it grows, so its blocks keep the same
  `start` and the server extends them (API.md §3).
- Drop intervals older than 14 days before sending, and send ≤ 500 per request —
  one bad interval rejects the whole request.
- CLI entry point: `companion/cli.py` with `main()` (wired up in `pyproject.toml`).
- `gsoc-tracker sync` uploads; `gsoc-tracker sync --dry-run` **prints the exact JSON
  it would send** and sends nothing. This is our main trust feature — make it readable.

**Done when:** dry-run on a machine with non-GSoC sessions shows only GSoC ones.

## [C4] Install + scheduling guide
labels: companion, docs
day: Fri

`pipx install git+https://github.com/MassGethu/GSOC_Contributor_Tracker` (from the
repo **root**, so the shared `core/` package is installed too — not
`#subdirectory=companion`), then `gsoc-tracker login <token>`. Hourly scheduling guides for macOS (launchd),
Linux (cron) and Windows (Task Scheduler).

**Done when:** a Windows user and a Mac user both get an automatic hourly sync from the guide alone.

## [C5] Antigravity research spike (time-boxed, NOT in v1)
labels: companion, research
day: after Sun

Max 4 hours. Can we read session timestamps + cwd from
`~/.gemini/antigravity*/conversations/*.pb` without the schema? Report findings
in `docs/antigravity.md`. No production code.

## [P1] Pilot with 3 students, then all 15
labels: maintainer
day: Sat

Morning: onboard 3 students on Windows, Mac and Linux if possible; watch them
install without helping. Fix what breaks. Evening: onboard the remaining 12.

**Done when:** 15 rows on the dashboard with real data from at least two sources each.
