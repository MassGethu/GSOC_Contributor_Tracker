# DevForge GSoC Tracker

Shows whether each student in our college GSoC group is putting time into their GSoC repo,
and how. It is an engagement signal, not proof of productive work, and it never ranks students.

**Live:** https://gsoc-contributor-tracker.vercel.app

## What it counts

All time is scoped to the student's registered GSoC repo (or their fork) and counted once
across sources.

| Time in… | Collected by |
|---|---|
| Code editor | Hackatime (the server pulls it) |
| AI chats tagged as GSoC (ChatGPT, Claude, Gemini) | Browser extension |
| Coding agents (Claude Code, Codex, Antigravity): only when the student typed | Companion CLI |
| Pull requests | GitHub (the server pulls them) |

**Privacy:** only start and end times leave a student's machine. Never chat text, prompts,
code, file paths or chat titles. The server rejects anything else.

## How to use it

- **Students:** follow the [student guide](docs/SETUP.md). It takes about 15 minutes, once.
- **Mentors:** sign in with GitHub and open **Mentor** in the top bar. It shows who needs
  you (help requests, quiet weeks, effort down) and each student's file. To add a mentor, list
  their GitHub username under *Mentors* in Django admin (`/admin/`). Staff accounts are mentors
  automatically.
- **Everyone signed in:** the members table at `/dashboard/`, sorted by name.
- **Club website:** a no-names summary widget; see [docs/widget.md](docs/widget.md).

## Develop

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt -r backend/requirements.txt
pytest                                   # core + companion tests (repo root)
cd backend && cp .env.example .env && python manage.py migrate && python manage.py runserver
```

Then run `pytest` inside `backend/` for the server tests. The backend needs Python 3.12+.
Extension tests: `cd extension && node --test`.

| Folder | What |
|---|---|
| `core/` | The one shared time rule (`intervals.py`), used everywhere |
| `backend/` | Django server: ingest API, dashboard, Hackatime/GitHub sync ([backend/README.md](backend/README.md)) |
| `extension/` | Chrome extension (Manifest V3) |
| `companion/` | Python CLI that reads coding-agent logs ([docs/formats.md](docs/formats.md)) |
| `fixtures/`, `tests/` | Synthetic agent logs and the tests that use them |

**Reference:** [API contract](docs/API.md) · [agent log formats](docs/formats.md) ·
[deploying](backend/DEPLOY.md) · [how we work](CONTRIBUTING.md) ·
[project rules and decisions](DEVFORGE_GSOC_TRACKER_MASTER_CONTEXT.md) (agents read this first).
