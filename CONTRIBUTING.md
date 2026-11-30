# Contributing to the GSoC Tracker

None of the **Workflow** steps are strict rules — follow them if you want because it's good
practice for GSoC. The privacy rule and the Ground rules are not optional.

## The one rule that overrides everything

**No client may send anything except time intervals.** No message text, prompts,
file contents, file paths, chat titles or raw session IDs. If your PR touches
`extension/` or `companion/`, the reviewer will check exactly what leaves the
student's machine. PRs that send more than `docs/API.md` allows are rejected,
no matter how useful the extra data would be.

## Workflow

1. **Pick an issue.** Comment "I'll take this" and get assigned. Don't start work
   on an unassigned issue — two people building the same thing wastes a day we
   don't have.
2. **Branch** from `main`: `b2-ingest-endpoint`, `e3-active-timer`, etc.
   (issue ID + short name).
3. **Keep PRs small.** One issue per PR. If it's over ~400 lines, split it. (Not a hard cap btw, its okay if its more... Its just for professionalism (:              ))
4. **Open the PR early** as a draft if you're stuck — that's how you ask for help.
5. **Automated review.** Claude Code reviews every PR and leaves comments. Fix
   what it flags, or reply explaining why it's wrong. It is a first pass, not
   an approval.
6. **Human review.** The maintainer reviews and merges. Expect change requests —
   that's normal in open source, not a judgement on you.
7. **Squash merge** into `main`. Delete your branch.

`main` is protected: no direct pushes, CI must pass, one maintainer approval.

## Ground rules

- **The API contract is fixed.** `docs/API.md` can only change through a PR the
  maintainer approves, because it breaks the other teams.
- **Time logic lives in `core/intervals.py` only.** The extension ports it to JS;
  the backend and companion import it. Don't write your own gap/merge rules.
- **Tests or it didn't happen.** Parsers need fixture-based tests; the ingest
  endpoint needs tests for every rule in API.md §3.
- **Fixtures must be sanitised.** Before committing a real Codex/Claude Code
  session file to `fixtures/`, replace every message's content with `"<redacted>"`
  and paths with `/home/student/kolibri`. Keep timestamps and structure.
- **Secrets** (Hackatime client secret, Django `SECRET_KEY`, tokens) go in `.env`,
  never in commits. `.env` is in `.gitignore`.

## Commit messages

```
b2: reject unknown fields in ingest payload

Strict schema so clients can't accidentally send chat content.
Closes #7
```

## Getting help

Stuck for more than an hour? Post in the club channel with: what you tried,
what you expected, what happened. Same format you'd use with a real maintainer.
