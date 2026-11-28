"""What the plan assumed, and the shape of the Definition of Done (DoD).

Usage: python plan_and_dod.py "$KAVAL_REPO"
Reads ROADMAP.md at the first commit and at HEAD, and CLAUDE.md at HEAD, through `git show`.
Prints parsed numbers and line numbers only, not document text.
"""

from __future__ import annotations

import re

from common import git, repo_arg

PLAN = re.compile(r"~(\d+) weeks at (\d+)[\u2013-](\d+) hrs?/week")
CADENCE = re.compile(r"Sessions are (\d+)[\u2013-](\d+) hours, roughly weekly")


def find(pattern: re.Pattern[str], text: str) -> tuple[int, tuple[str, ...]] | None:
    for no, line in enumerate(text.splitlines(), 1):
        if m := pattern.search(line):
            return no, m.groups()
    return None


def main() -> None:
    repo = repo_arg()
    first = git(repo, "rev-list", "--max-parents=0", "HEAD").split()[0]
    for label, rev in (("first commit", first), ("HEAD", "HEAD")):
        hit = find(PLAN, git(repo, "show", f"{rev}:ROADMAP.md"))
        if hit:
            weeks, lo, hi = (int(x) for x in hit[1])
            print(f"ROADMAP.md at {label}: line {hit[0]}: {weeks} weeks at {lo}-{hi} h/week "
                  f"= {weeks * lo}-{weeks * hi} h")
        else:
            print(f"ROADMAP.md at {label}: plan line not found")
    claude = git(repo, "show", "HEAD:CLAUDE.md")
    hit = find(CADENCE, claude)
    if hit:
        print(f"CLAUDE.md line {hit[0]}: sessions {hit[1][0]}-{hit[1][1]} h, roughly weekly")
    lines = claude.splitlines()
    start = next(i for i, ln in enumerate(lines) if ln.startswith("## Definition of Done"))
    end = next(i for i in range(start + 1, len(lines)) if lines[i].startswith("## Commands"))
    items = [i + 1 for i in range(start, end) if re.match(r"^\d+\. ", lines[i])]
    print(f"DoD section: lines {start + 1}-{end}; numbered items={len(items)}")


if __name__ == "__main__":
    main()
