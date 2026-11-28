"""Scope growth: ROADMAP.md checkbox counts per phase at fixed dates, plus header status.

Usage: python scope.py "$KAVAL_REPO"
A "task" is a markdown checkbox line inside a "## Phase N" section. Counts are a proxy: some
growth is existing work being split into smaller items, not only new scope.
Header status is the marker at the end of the phase heading ([x] done, [~] in progress,
[ ] not started, [-] retired).
"""

from __future__ import annotations

import re

from common import git, repo_arg

DATES = ["2026-09-08", "2026-09-15", "2026-10-01", "2026-10-15", "2026-11-01",
         "2026-11-14", "2026-11-15", "2026-11-19", "2026-11-23"]
PHASE = re.compile(r"^## Phase (\d+)\b.*?`(\[[ x~\-]\])`\s*$")
BOX = re.compile(r"^\s*- \[([ xX\-])\]")


def parse(text: str) -> tuple[dict[int, list[int]], dict[int, str], int, int]:
    tasks: dict[int, list[int]] = {}
    marks: dict[int, str] = {}
    phase: int | None = None
    all_boxes = all_done = 0
    for line in text.splitlines():
        if m := re.match(r"^## Phase (\d+)", line):
            phase = int(m.group(1))
            tasks.setdefault(phase, [0, 0])
            if h := PHASE.match(line):
                marks[phase] = h.group(2)
            continue
        if line.startswith("## "):
            phase = None
        if b := BOX.match(line):
            all_boxes += 1
            all_done += b.group(1) in "xX"
            if phase is not None:
                tasks[phase][0] += 1
                tasks[phase][1] += b.group(1) in "xX"
    return tasks, marks, all_boxes, all_done


def closed(marks: dict[int, str]) -> int:
    return sum(1 for k, v in marks.items() if k <= 8 and v == "[x]")


def main() -> None:
    repo = repo_arg()
    print("date: tasks in phases 0-8 (done) | P4 | P8 | P9 | phase headers marked [x]")
    for date in DATES:
        rev = git(repo, "rev-list", "-1", f"--before={date}T23:59:59+05:30", "HEAD").strip()
        tasks, marks, boxes, done = parse(git(repo, "show", f"{rev}:ROADMAP.md"))
        core = [v for k, v in tasks.items() if k <= 8]
        total = sum(v[0] for v in core)
        got = sum(v[1] for v in core)
        p = {k: tasks.get(k, [0, 0]) for k in (4, 8, 9)}
        print(f"{date}: {total} ({got}) | P4 {p[4][0]} | P8 {p[8][0]} | P9 {p[9][0]} | "
              f"phases 0-8 closed [x]: {closed(marks)}/9")
        if date == DATES[-1]:
            print(f"whole file at HEAD: {boxes} checkboxes, {done} ticked")


if __name__ == "__main__":
    main()
