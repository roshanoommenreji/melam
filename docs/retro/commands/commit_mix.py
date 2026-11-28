"""Commit mix: conventional-commit types, file-touch mix, most-touched documents.

Usage: python commit_mix.py "$KAVAL_REPO"
Only commit-subject PREFIXES (feat, fix, ...) are counted; subjects are never printed.
"docs" means a path under docs/ or any *.md file; everything else is "code".
"""

from __future__ import annotations

import re
from collections import Counter

from common import git, repo_arg

PREFIX = re.compile(r"^([a-zA-Z]+)(\(.*\))?!?:")
HOT = {
    "ROADMAP.md": lambda f: f == "ROADMAP.md",
    "docs/journal/*": lambda f: f.startswith("docs/journal/"),
    "docs/labs/*": lambda f: f.startswith("docs/labs/"),
    "docs/adr/*": lambda f: f.startswith("docs/adr/"),
    "docs/repo-guide.md": lambda f: f == "docs/repo-guide.md",
    "CLAUDE.md": lambda f: f == "CLAUDE.md",
}


def is_doc(path: str) -> bool:
    return path.startswith("docs/") or path.endswith(".md")


def pct(n: int, d: int) -> str:
    return f"{n} ({100 * n / d:.0f}%)"


def main() -> None:
    repo = repo_arg()
    subjects = git(repo, "log", "--no-merges", "--format=%s").splitlines()
    types = Counter((m.group(1).lower() if (m := PREFIX.match(s)) else "other") for s in subjects)
    print(f"non-merge commits: {len(subjects)}")
    for name, n in types.most_common():
        print(f"  type {name}: {pct(n, len(subjects))}")

    rows = git(repo, "log", "--no-merges", "--format=%an|%s").splitlines()
    human = Counter()
    bots = 0
    for row in rows:
        author, _, subject = row.partition("|")
        if author.endswith("[bot]"):
            bots += 1
        else:
            human[m.group(1).lower() if (m := PREFIX.match(subject)) else "other"] += 1
    nh = sum(human.values())
    print(f"bot-authored commits={bots} (all counted above); human-authored={nh}")
    for name, n in human.most_common():
        print(f"  human type {name}: {pct(n, nh)}")

    raw = git(repo, "log", "--no-merges", "--name-only", "--format=@@%H")
    commits = [[ln for ln in blk.splitlines()[1:] if ln] for blk in raw.split("@@")[1:]]
    commits = [c for c in commits if c]
    mix: Counter[str] = Counter()
    hot: Counter[str] = Counter()
    for files in commits:
        flags = [is_doc(f) for f in files]
        mix["docs-only" if all(flags) else "code+docs" if any(flags) else "code-only"] += 1
        for name, test in HOT.items():
            if any(test(f) for f in files):
                hot[name] += 1
    n = len(commits)
    print(f"commits with files: {n}")
    for name in ("docs-only", "code+docs", "code-only"):
        print(f"  {name}: {pct(mix[name], n)}")
    print(f"  touching docs at all: {pct(mix['docs-only'] + mix['code+docs'], n)}")
    for name, v in hot.most_common():
        print(f"  commits touching {name}: {pct(v, n)}")


if __name__ == "__main__":
    main()
