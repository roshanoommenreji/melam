"""CI run durations and PR merge latency, via read-only `gh` queries.

Usage: python ci_and_merge.py "$KAVAL_REPO"      (CI part needs `gh` logged in)
Run time = updatedAt - startedAt of the last 300 workflow runs via gh (an approximation).
Merge latency = PR merge commit date minus the PR's last commit date (git only).
Only numbers are printed.
"""

from __future__ import annotations

import json
import re
import subprocess
from collections import defaultdict
from datetime import datetime
from statistics import median

from common import git, repo_arg

MERGE = re.compile(r"^Merge pull request #\d+ from (\S+)")


def gh(repo: str, *args: str) -> list[dict]:
    out = subprocess.run(["gh", *args], cwd=repo, capture_output=True, text=True,
                         encoding="utf-8", check=True)
    return json.loads(out.stdout)


def when(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def pctl(values: list[float], q: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, round(q * (len(ordered) - 1)))]


def main() -> None:
    repo = repo_arg()
    runs = gh(repo, "run", "list", "--limit", "300", "--json",
              "workflowName,startedAt,updatedAt,status")
    by_wf: dict[str, list[float]] = defaultdict(list)
    for r in runs:
        if r["status"] == "completed":
            minutes = (when(r["updatedAt"]) - when(r["startedAt"])).total_seconds() / 60
            by_wf[r["workflowName"]].append(minutes)
    print(f"runs analysed={sum(len(v) for v in by_wf.values())}")
    for name, v in sorted(by_wf.items(), key=lambda kv: -len(kv[1])):
        print(f"  {name}: n={len(v)} median={median(v):.1f} min p90={pctl(v, 0.9):.1f} "
              f"max={max(v):.1f}")

    groups: dict[str, list[float]] = defaultdict(list)
    rows = git(repo, "log", "--merges", "--format=%cI|%P|%s").splitlines()
    tips = [r.split("|")[1].split()[1] for r in rows if len(r.split("|")[1].split()) == 2]
    dates: dict[str, str] = {}
    for sha in set(tips):
        dates[sha] = git(repo, "show", "-s", "--format=%cI", sha).strip()
    for row in rows:
        merged, parents, subject = row.split("|", 2)
        m = MERGE.match(subject)
        ps = parents.split()
        if not m or len(ps) != 2:
            continue
        minutes = (when(merged) - when(dates[ps[1]])).total_seconds() / 60
        prefix = (m.group(1) or "").split("/", 1)[-1].split("/")[0]
        group = "feat/fix/infra" if prefix in {"feat", "fix", "infra"} else prefix
        groups[group].append(max(minutes, 0))
        groups["ALL"].append(max(minutes, 0))
    print(f"merged PRs analysed={len(groups['ALL'])}")
    for name in ("ALL", "feat/fix/infra", "docs", "release"):
        v = groups.get(name)
        if v:
            print(f"  last commit -> merge, {name}: n={len(v)} median={median(v):.1f} min "
                  f"p90={pctl(v, 0.9):.1f} min")


if __name__ == "__main__":
    main()
