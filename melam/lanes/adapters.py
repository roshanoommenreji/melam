"""Executor adapters (C05 behaviour 6 and 7): data the coordinator runs, never run here.

`claude --bg -n <name> "<prompt>"` was checked against Claude Code 2.1.327: options come first
and the prompt is the one positional argument, so this order is right.
"""

from __future__ import annotations

import re
from pathlib import Path

from melam.blueprint.model import WorkPackage

from .brief import branch_name
from .model import LaunchPlan, NotAvailable

EXECUTORS = ("native", "projects", "scion")
_WP_IN_BRANCH = re.compile(r"^wp/(WP-\d{2,3})(?:-|$)")


def _worktree(root: Path, wp_id: str) -> str:
    return (root / ".claude" / "worktrees" / wp_id).as_posix()


def _prompt(wp: WorkPackage, brief: Path) -> str:
    return (
        f"You are the {wp.id} lane of Melam. Read {brief.as_posix()} and follow it exactly: it is "
        f"your whole brief. Tests first, change only your Owns, open one PR, never merge. "
        f"Report with one line: {wp.id}: <status> — <summary>."
    )


def launch_plan(executor: str, wp: WorkPackage, brief: Path, root: Path) -> LaunchPlan:
    """How to start the lane on `executor`. `scion` raises NotAvailable; unknown is ValueError."""
    if executor not in EXECUTORS:
        raise ValueError(f"executor {executor!r} is not one of: {', '.join(EXECUTORS)}")
    if executor == "scion":
        raise NotAvailable("executor scion is not available yet (a spike for later); use native")
    branch = branch_name(wp)
    cwd = _worktree(root, wp.id)
    if executor == "projects":
        text = brief.read_text(encoding="utf-8")
        return LaunchPlan("projects", wp.id, branch, cwd, [], text)
    prompt = _prompt(wp, brief)
    return LaunchPlan(
        "native", wp.id, branch, cwd,
        argv=["claude", "--bg", "-n", wp.id, prompt],
        prompt=prompt,
        setup=[["git", "worktree", "add", "-b", branch, cwd, "origin/main"]],
        agent_spec={"name": wp.id, "isolation": "worktree", "prompt": prompt},
    )


def rebase_plan(branches: list[str], root: Path) -> list[list[str]]:
    """After a merge: for each open lane branch, `git fetch` then `git rebase origin/main`."""
    out: list[list[str]] = []
    for branch in branches:
        m = _WP_IN_BRANCH.match(branch)
        where = _worktree(root, m.group(1)) if m else root.as_posix()
        out.append(["git", "-C", where, "fetch", "origin"])
        out.append(["git", "-C", where, "rebase", "origin/main"])
    return out
