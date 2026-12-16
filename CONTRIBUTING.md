# How we work

## The rule above everything

**No client may send anything except time intervals.** No message text, prompts, file
contents, file paths, chat titles or raw session IDs. PRs touching `extension/` or
`companion/` are checked for exactly what leaves the student's machine, and anything beyond
[API.md](docs/API.md) §3 is rejected, however useful.

## Making a change

These steps are good GSoC practice rather than strict rules; the privacy rule above and the
ground rules below are not optional.

1. **Pick or open an issue** and say you're taking it, so two people don't build the same thing.
2. **Branch from `main`**, named after the issue: `c7-desktop-apps`, `b3-signin`, …
   (Collaborators push branches here; nobody pushes to `main`.)
3. **Keep it to one issue per PR**, in one or two commits. Open a draft early if you're stuck.
4. **Run the tests** (see the README's *Develop* section). For extension or companion
   changes, paste a sample payload in the PR (`gsoc-tracker sync --dry-run`).
5. **Review:** the maintainer checks the branch out, reviews it against the master context §10
   with Claude Code, and comments. Change requests are normal, not a judgement on you.
6. **Merge:** the maintainer approves and merges. CI must pass; `main` is protected.

## Ground rules

- **`docs/API.md` is the contract.** It changes only through a PR the maintainer approves.
- **Time logic lives only in `core/intervals.py`.** The extension's JS port must pass
  `core/test_vectors.json`. Never write your own gap or merge rules.
- **Tests or it didn't happen.** Parsers are tested against `fixtures/`, which are
  **synthetic**: generate them with `fixtures/make_fixtures.py`, never commit real logs.
- **Secrets** go in `.env` (git-ignored), never in commits.

Commit message: `c7: count desktop ChatGPT time` + a line on why + `Closes #64`.

## Releasing the extension

Bump `version` in `extension/manifest.json`, run `python3 scripts/package_extension.py`, and
attach `dist/gsoc-tracker-extension-<version>.zip` to a GitHub release.

Stuck for more than an hour? Ask in the club channel: what you tried, what you expected,
what happened.
