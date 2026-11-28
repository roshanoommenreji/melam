"""Pull-request anatomy from merge commits: branch prefixes, PRs per ticket, one worked example.

Usage: python pr_anatomy.py "$KAVAL_REPO" [KAV-171]
Only PR numbers, branch PREFIXES and KAV-n keys found in branch names are used or printed.
A ticket's PR count only includes PRs whose branch name carries its key, so release PRs that
promote the ticket are not attributed to it (the real PR cost per ticket is higher).
"""

from __future__ import annotations

import re
import sys
from collections import Counter, defaultdict
from statistics import median

from common import git, repo_arg

MERGE = re.compile(r"^Merge pull request #(\d+)(?: from (\S+))?")
FEATURE = {"feat", "fix", "infra"}


def main() -> None:
    repo = repo_arg()
    example = sys.argv[2] if len(sys.argv) > 2 else "KAV-171"
    subjects = git(repo, "log", "--merges", "--format=%s").splitlines()
    prs: list[tuple[int, str, str]] = []  # (number, prefix, branch)
    syncs = 0
    for s in subjects:
        m = MERGE.match(s)
        if not m:
            syncs += 1
            continue
        branch = (m.group(2) or "").split("/", 1)[-1]
        prs.append((int(m.group(1)), branch.split("/")[0] or "other", branch))
    n = len(prs)
    print(f"merged PRs={n}; other merge commits (branch syncs etc.)={syncs}")
    by = Counter(p for _, p, _ in prs)
    print("by branch prefix:", ", ".join(f"{k} {v}" for k, v in by.most_common()))
    feat = sum(by[k] for k in FEATURE)
    doc_rel = by["docs"] + by["release"]
    print(f"feat+fix+infra={feat} ({100 * feat / n:.0f}%)")
    print(f"docs+release={doc_rel} ({100 * doc_rel / n:.0f}%)")
    print(f"everything except feat/fix/infra={n - feat} ({100 * (n - feat) / n:.0f}%)")

    tickets: dict[str, list[tuple[int, str]]] = defaultdict(list)
    for num, prefix, branch in prs:
        for key in {k.upper() for k in re.findall(r"KAV-\d+", branch, re.I)}:
            tickets[key].append((num, prefix))
    multi = [k for k, v in tickets.items() if len(v) >= 2]
    proof = [
        k
        for k, v in tickets.items()
        if {p for _, p in v} & FEATURE and "docs" in {p for _, p in v}
    ]
    sizes = [len(v) for v in tickets.values()]
    share = 100 * len(multi) / len(tickets)
    print(f"tickets with a PR={len(tickets)}; with >=2 PRs={len(multi)} ({share:.0f}%)")
    print(f"tickets with a feat/fix/infra PR plus a separate docs PR={len(proof)}")
    print(f"PRs per ticket (branch-keyed): median={median(sizes)} max={max(sizes)}")

    key = example.upper()
    print(f"{key}: keyed PRs={sorted(tickets.get(key, []))}")
    nums = sorted(n_ for n_, _, _ in prs)
    first = min((n_ for n_, _ in tickets.get(key, [])), default=None)
    if first:
        last = max(n_ for n_, _ in tickets[key])
        span = [(num, p) for num, p, _ in sorted(prs) if first <= num <= last]
        print(f"{key}: all PRs #{first}-#{last}:", " ".join(f"#{a}={b}" for a, b in span))
    print(f"highest PR number={nums[-1]}")


if __name__ == "__main__":
    main()
