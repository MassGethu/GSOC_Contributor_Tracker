# GSoC Tracker

Engagement tracker for our college GSoC community: editor time (Hackatime),
time in AI chats the student tagged as GSoC, and human-active time in coding
agents (Codex, Claude Code, Antigravity) — all scoped to the student's registered GSoC repo,
deduplicated, and shown on one dashboard.

**Only time intervals are ever collected. Never chat content, prompts or code.**

**Students:** set it up in 15 minutes with [docs/SETUP.md](docs/SETUP.md).

**Running a demo:** [docs/DEMO.md](docs/DEMO.md).

## Layout

```
DEVFORGE_GSOC_TRACKER_MASTER_CONTEXT.md   Start here (humans and agents)
docs/API.md          The contract between backend, extension and companion. Read first.
core/intervals.py    The one shared time logic (sessionize, union, daily totals)
tests/               pytest
ISSUES.md            v1 work plan; `scripts/create_issues.py` files it on GitHub
CONTRIBUTING.md      How we work (PRs, review, privacy rule)
backend/             Django app            (skeleton ready — B1–B6; see backend/README.md)
extension/           Chrome MV3 extension  install: docs/extension.md
companion/           Python CLI            install: docs/companion.md · formats: docs/formats.md
```

## Quick start

```bash
pip install -r requirements.txt
pytest                                    # core logic tests (run from the repo root)
python scripts/create_issues.py           # preview the issue list
python scripts/create_issues.py --create  # file them on GitHub (needs `gh auth login`)
```

Backend setup: [backend/README.md](backend/README.md).
