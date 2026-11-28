"""Waiting and human-gate signals in the docs, counted as matching lines (case-insensitive).

Usage: python journal_signals.py "$KAVAL_REPO"
Counts lines in tracked docs/ files at HEAD that contain each phrase, and prints only counts,
plus the earliest journal date and the file:line of the spec-first discussion.
"""

from __future__ import annotations

import subprocess

from common import git, repo_arg

PHRASES = ["waiting", "waits for", "typed go", "Roshan's go", "his merge", "corrected", "blocked"]


def count_lines(repo: str, phrase: str) -> int:
    out = subprocess.run(
        ["git", "-C", repo, "grep", "-i", "-h", "-F", "-e", phrase, "HEAD", "--", "docs"],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    return len(out.stdout.splitlines())


def main() -> None:
    repo = repo_arg()
    for p in PHRASES:
        print(f'"{p}": {count_lines(repo, p)} lines')
    journals = sorted(f for f in git(repo, "ls-files", "docs/journal").split() if f.endswith(".md"))
    print(f"journal files={len(journals)}; earliest={journals[0].rsplit('/', 1)[-1][:-3]}")
    hit = subprocess.run(
        ["git", "-C", repo, "grep", "-n", "-i", "-o", "spec-first", "HEAD",
         "--", "docs/journal/2026-11-19.md"],
        capture_output=True, text=True, encoding="utf-8",
    ).stdout.splitlines()
    for line in hit:
        no = line.rsplit(":", 2)[-2]
        print(f"spec-first discussion: docs/journal/2026-11-19.md:{no}")


if __name__ == "__main__":
    main()
