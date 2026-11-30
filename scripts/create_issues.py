#!/usr/bin/env python3
"""File every `## [ID] Title` block in ISSUES.md as a GitHub issue.

Usage (from the repo root, logged in with `gh auth login`):
    python scripts/create_issues.py            # preview only
    python scripts/create_issues.py --create   # actually create labels + issues
"""
import json
import re
import subprocess
import sys
from pathlib import Path

HEADER = re.compile(r"^## \[(?P<id>[A-Z]\d+)\] (?P<title>.+)$")


def parse(text: str):
    issues, cur = [], None
    for line in text.splitlines():
        m = HEADER.match(line)
        if m:
            cur = {"title": f"[{m['id']}] {m['title']}", "labels": [], "body": []}
            issues.append(cur)
        elif cur is not None:
            if line.startswith("labels:"):
                cur["labels"] = [l.strip() for l in line[7:].split(",") if l.strip()]
            elif line.startswith("day:"):
                cur["labels"].append("day: " + line[4:].strip())
            else:
                cur["body"].append(line)
    for i in issues:
        i["body"] = "\n".join(i["body"]).strip()
    return issues


def main():
    issues = parse((Path(__file__).parent.parent / "ISSUES.md").read_text())
    create = "--create" in sys.argv
    labels = sorted({l for i in issues for l in i["labels"]})

    for i in issues:
        print(f"{i['title']}  {i['labels']}")
    if not create:
        print(f"\n{len(issues)} issues, {len(labels)} labels. Re-run with --create.")
        return

    # Skip issues that already exist, so re-running never files duplicates.
    listed = subprocess.run(
        ["gh", "issue", "list", "--state", "all", "--limit", "500", "--json", "title"],
        check=True, capture_output=True, text=True)
    existing = {issue["title"] for issue in json.loads(listed.stdout)}

    for label in labels:
        subprocess.run(["gh", "label", "create", label, "--force"], check=True)
    for i in issues:
        if i["title"] in existing:
            print(f"skip (already filed): {i['title']}")
            continue
        cmd = ["gh", "issue", "create", "--title", i["title"], "--body", i["body"]]
        for label in i["labels"]:
            cmd += ["--label", label]
        subprocess.run(cmd, check=True)


if __name__ == "__main__":
    main()
