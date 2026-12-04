# Mentor dashboard: the full plan

A single source for every phase of the mentor dashboard: why it exists, the rule that limits it,
what is built, what comes next, and the rules every PR follows. Start any new chat about the
mentor dashboard by reading this file and `DEVFORGE_GSOC_TRACKER_MASTER_CONTEXT.md`.

Last updated 2 Dec 2026: Phase 1 merged (#54, #55); Phase 2 part A merged (#56), part B in review.

---

## 1. The rule above every feature: keep it light

A club tool dies when it becomes a chore. Building everything in this plan would be great, but
not if mentors or students stop opening the tracker because it asks too much of them.

Every feature must pass these tests, or be cut or shrunk:

1. **It saves a mentor time.** It answers a question the mentor already has ("who needs me?",
   "what is X stuck on?") in seconds. A feature that only adds something to look at doesn't count.
2. **Nothing new is mandatory for students.** Anything a student could fill in is optional, and
   leaving it empty is never flagged as a failure.
3. **Computed beats typed.** Prefer signals we already store over anything someone has to enter.
4. **Quiet when there is nothing to do.** An empty queue says "Nobody needs you this week."
   It doesn't fill the space with charts.
5. **Compare people only with themselves.** No rankings by hours, no leaderboards. Reasons
   rank the queue; hours never do.
6. **No notification systems.** We send no pings, emails or badges unless a later phase proves
   they are needed (see E3).

If building a feature shows that it breaks one of these, stop and propose cutting it.

---

## 2. Decisions already made

| Date | Decision |
|---|---|
| 2 Dec | Mentors are staff accounts (faculty) plus GitHub usernames listed in Django admin (`tracker.Mentor`), matched case-insensitively. Sign-in stays GitHub. |
| 2 Dec | `/dashboard/mentor/` is for mentors only; students get a 403. The nav shows **Mentor** only to mentors, and the old "This week" label is gone. |
| 2 Dec | A mentor with no linked students sees everyone. Linking students (`Mentor.students`) matters only once seniors mentor juniors, so it is never a required chore. |
| 2 Dec | Open question 2 (who sees named data): the members table stays visible to consented members; the mentor area is mentors only. |
| 2 Dec | The queue ranks by reason (blocked > quiet > effort down against their own usual > no PR), never by hours. |
| 2 Dec | Private mentor notes and handled blockers are visible to mentors only and are deleted with the student's data. |
| 2 Dec | B3 extends the existing season view (`/dashboard/season/`) instead of adding a second heatmap: week cells link to the member's 7 days, say their value in text, and mentors get the My students / Everyone switch. Weeks stay season weeks, so they line up with milestones. |
| 2 Dec | B5 (milestone progress) is pushed to later: milestones are shared dates, and nothing yet defines a student "reaching" one. |
| 2 Dec | C3 (PR review status) is deferred until after the pilot: about 2 extra GitHub calls per open PR per hour; revisit with real open-PR counts. |
| 2 Dec | D2: replying to a note with an open blocker shows "Also mark the blocker handled", ticked by default. |
| 4 Dec | Blockers move from weekly notes to **Request mentor help** (`HelpRequest`): the queue's top reason is now *Asked for help*; D3 "handled" and the reply-and-handle checkbox apply to help requests; weekly notes and help requests are seen only by the student and mentors. |
| 2 Dec | C6 and D2 are fields on `WeeklyNote`, not new models (one link and one reply per note; deleted with the note). The chat link and replies are visible only to the student and mentors, not to other members. |

---

## 3. All features at a glance

**Status:** ✅ merged · ◐ partly there · ☐ to do

| # | Feature | What it gives mentors | Data | Phase | Status |
|---|---|---|---|---|---|
| A1 | Mentor role | Staff, or a GitHub username in admin | `Mentor` | 1 | ✅ #54 |
| A2 | Mentor-only area | 403 for students, a Mentor nav item | `web/roles.py` | 1 | ✅ #54 |
| A3 | Assigned students | My students / Everyone switch | `Mentor.students` | 1 | ✅ #54 |
| B1 | Needs-attention queue | Blocked, quiet, effort down, no PR, ranked by need | Have | 1 | ✅ #55 |
| B2 | Cohort table | Last 7 days vs the 7 before, trend, six weekly bars, last active, PRs, note status | Have | 1 | ✅ #55 |
| C1 | Student file | Reasons, trend, time by source, notes, PRs, docs, journey | Have | 1 | ✅ #55 |
| C2 | Notes history | Notes and help requests over time; repeated hitches marked (help requests since 4 Dec) | Have | 1 | ✅ #55 |
| D1 | Private mentor notes | Notes only mentors see | `MentorNote` | 1 | ✅ #55 |
| D3 | Mark a blocker handled | Records who and when; can be reopened (help requests since 4 Dec) | `HelpRequest.handled_*` | 1 | ✅ #55 |
| C4 | Doc summaries on the file | The AI summary next to each PR; PRs with no doc | Have (D2) | 2 | ✅ #56 (tested: plain fact, no fetch on page view) |
| B3 | Cohort heatmap | Students × season weeks, shaded by effort; dips and dropouts at a glance | Have | 2 | ✅ #56, on the season view |
| B5 | Milestone progress | Where each student is against the season's milestones | Have (`Milestone`, journey) | later | ☐ pushed to later (needs a definition of "reached") |
| C3 | PR review status | Open / review requested / changes requested / approved / stale, and days since last activity | **New:** GitHub review state | after pilot | ☐ deferred (cost: ~2 calls per open PR per hour) |
| C6 | Chat spot-check link | An optional chat link on the weekly note; mentors tick "checked" | `WeeklyNote.chat_*` | 2 | ✅ Phase 2 part B |
| D2 | Reply to a weekly note | A mentor comment the student sees on their notes | `WeeklyNote.reply*` | 2 | ✅ Phase 2 part B (with a "mark handled" box, on by default) |
| A4 | Faculty view and exports | Read-only overview of all mentors and students | Have | 3 | ☐ |
| A5 | Access log | Which mentor opened which student file | New, small | 3 | ☐ |
| B4 | Week digest | A short "what happened" on the mentor home | Have | 3 | ☐ |
| C5 | Agent vs human time | Agent time as a share of human time, shown for information, never scored | Have | 3 | ☐ |
| D4 | Follow-up reminder | "Check on X Friday", shown in the queue on that date | New, small | 3 | ☐ |
| D5 | Suggest an issue | Pin a good-first-issue link to a student | New, small | 3 | ☐ |
| E1 | Weekly cohort AI summary | One paragraph: who's moving, who's stuck, common blockers | Have; Groq key (maintainer) | 3 | ☐ |
| E2 | Faculty export | CSV or PDF of the season per student | Have | 3 | ☐ |
| E3 | Email or Telegram digest | Monday digest of the queue | New sending setup and secrets | 3 | ☐ only if mentors ask for it |

---

## 4. What exists now (Phase 1 and Phase 2)

The code to read before starting the next phase:

| Piece | Where |
|---|---|
| Roles | `web/roles.py`: `is_mentor`, `mentor_required`, the `web.roles.context` processor |
| Models | `tracker/models.py`: `Mentor` (A1, A3), `MentorNote` (D1), `HelpRequest` (D3 handled, reply), `WeeklyNote.chat_*` (C6), `WeeklyNote.reply*` (D2), `Milestone`, `PullRequest`, `Document` |
| Queue and cohort | `web/mentor.py`: `cohort()`, `queue()`, `echoes()`, `repeats()`, plus the constants `WEEKS`, `QUIET`, `DROP_FLOOR`, `DROP_RATIO`, `NO_PR`, `WEIGHTS` |
| Views | `web/mentor_views.py`: `home`, `student_file`, `note_add`, `note_delete`, `help_handled`, `help_reply`, `reply` (D2), `chat_checked` (C6); `web/note_views.py` `note_save` takes `chat_link`; `views.season` takes the A3 scope (B3) |
| Routes | `web/urls.py`: `mentor/`, `mentor/students/<username>/`, the note add/delete routes, `mentor/help/<id>/` and `mentor/help/<id>/reply/`, `mentor/weekly-notes/<id>/reply/` and `mentor/weekly-notes/<id>/chat/` |
| Shared parts | `dashboard.member`, `views._documentation`, `journey.context()` and `_journey.html` (the member page and the student file share these) |
| Tests | `tests/test_mentor.py`, `tests/test_mentor_access.py`, `tests/test_mentor_season.py`, `tests/test_mentor_notes_loop.py` (409 passing after Phase 2) |
| Docs | `docs/API.md` §6–7, and the decision log in the master context |

How things are defined, to keep consistent:

- A "week" in the queue and table is 7 IST days ending today, the same window as the members table.
- **Effort down:** the last 7 days fall under half the student's usual week (the median of the 3 weeks before), and only when that usual week is at least 2 h.
- **Quiet:** 7 or more days with no human activity.
- **No PR:** no PR opened in 3 weeks, and never for newcomers.

---

## 5. Phase 2 (next)

**Goal:** answer "how is the cohort doing across the season?" and "where is each PR stuck?", and
close the loop on weekly notes, without adding work for anyone.

Order, each item small enough to review alone:

1. **C4 check (quick):** confirm the student file lists PRs without a doc as plain facts, not
   warnings. Summaries are read-only: a page view must never start summarising.
2. **B3 Cohort heatmap** *(built on the season view, §2)*. One row per student, one column per week of the season (season weeks,
   counted from the season's first day so they line up with milestones). Shade = the union of human intervals; agent time never counts.
   - Clicking a cell opens that student's member page for that week (the J2 `?week=` links).
   - On phones it scrolls inside its own box and never widens the page.
   - Colour must not be the only way to read a value: give each cell a title or text.
   - Respect the A3 "My students / Everyone" switch.
3. **B5 Milestone progress** *(pushed to later, §2)*. Reuse the journey code. For each student, the season's
   milestones reached or passed, and who is behind the current one. State it as a plain fact,
   with no score or percent ranking.
4. **C3 PR review status** *(deferred until after the pilot, §2)*. Only if it fits the existing sync.
   - We store `PullRequest.state` (open/merged/closed) from the hourly `sync_github_prs`;
     review state is **not** stored.
   - First measure the cost: how many open PRs there are and the extra GitHub calls per hour
     (reviews per open PR), against rate limits and the existing token handling. Tell the
     maintainer the cost before adding calls.
   - If approved: store the review state and last-activity time during the hourly sync; pages
     never call GitHub. "Stale" means no activity for 7 days on an open PR.
5. **C6 Chat spot-check link.** An optional URL field on the weekly note. Mentors see it on
   the student file and can tick "checked" (who and when, as with D3).
   - It is never required, and a missing link is never flagged.
   - Validate it as an http(s) URL.
   - Cover it on the privacy page and in Delete my data.
6. **D2 Reply to a weekly note.** One short mentor reply per note (edit to change it, no
   thread), shown to the student under that week's note on their own page. There are no
   notifications: the student sees it next time they open the page.
   - Cover it on the privacy page and in Delete my data.
   - Decide with the maintainer whether a reply also counts as "handled" (D3) or stays
     separate.

Split into two sequential PRs, each branched from `main` after the previous one merges:
**part A** = C4 + B3 (and this file); **part B** = C6 + D2. B5 is pushed to later and C3 waits
until after the pilot (see §2).

---

## 6. Phase 3 (later, only what proves useful)

Pick from this list only after mentors have used Phases 1 and 2 for a few weeks, and only what
they actually ask for. Each one is small:

- **A4 Faculty view:** staff see every mentor's students and the cohort, read-only.
- **A5 Access log:** a row each time a mentor opens a student file, visible to staff. It builds
  trust, because the data is named.
- **B4 Week digest:** one short block on the mentor home: totals, new PRs, merges, docs, notes
  written and new blockers.
- **C5 Agent vs human time:** shown on the student file for information only, never ranked or
  flagged.
- **D4 Follow-up reminder:** a date on a private note; the student reappears in the queue on
  that date as "Follow up".
- **D5 Suggest an issue:** a pinned link the student sees on their page.
- **E1 Weekly cohort AI summary:** Groq, run from GitHub Actions like D2, built only from notes,
  PRs and doc summaries; it names which week it covers. The maintainer sets up the key.
- **E2 Faculty export:** CSV first; PDF only if asked.
- **E3 Digest by email or Telegram:** only if mentors say they forget to open the page. It needs
  secrets and setup that the maintainer does.

---

## 7. Rules for every PR in this plan

- Read `DEVFORGE_GSOC_TRACKER_MASTER_CONTEXT.md` and this file first.
- **Git:**
  - Branch from `main`; never stack PRs.
  - One or two commits per PR.
  - The maintainer merges. Don't release without a go-ahead.
- **Secrets:** never read, parse, test or print `.env` or any secret value. The maintainer does
  every secret step.
- **No AI attribution:** no Claude co-author line and no "Generated with Claude Code".
- **Time rules:**
  - IST days come from `core.intervals.IST`.
  - Totals use the union of human intervals (`core.intervals.union`).
  - Agent time is not activity.
- **Tests and checks:**
  - Add tests in `backend/tests`.
  - Run `DJANGO_DEBUG=1 python -m pytest -q` from `backend/`, plus `manage.py check` and
    `makemigrations --check`, and report the results.
- **Docs:** update `docs/API.md` §6–7, the privacy page and Delete my data when new data is
  stored, and add a decision-log line to the master context for each real decision.
- **UI:**
  - Follow the maintainer's CLAUDE.md UI rules, with impeccable as the lead skill.
  - No eyebrow labels above headings, and no one-sided coloured borders.
  - Nothing wider than 375 px on phones; tables scroll in their own box.
  - Staggers capped (6 × 30 ms or less); motion off under reduced motion; touch targets 44 px.
  - Check it in the built-in browser at 375, 900 and 1280 px.
- **Questions:** ask the maintainer with a question card about any real decision before coding,
  and state a short plan first.
- **Summary:** finish with what changed, why, and how it was verified, naming the key files and
  functions.

---

## 8. Prompt to start a phase in a new chat

```text
Read DEVFORGE_GSOC_TRACKER_MASTER_CONTEXT.md and docs/MENTOR_DASHBOARD_PLAN.md first and follow them.

Start Phase <2 or 3> of the mentor dashboard as described in the plan, section <5 or 6>.
Run git pull. Read the existing mentor code listed in section 4. Then give me a short plan, with
anything you think should be cut under the "keep it light" rule in section 1. Ask me about real
decisions with a question card before coding.
```

When a phase merges, update the status column in section 3 and the "What exists now" section,
so this file stays the one place to start from.
