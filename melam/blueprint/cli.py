"""`melam check` (K6): K1 and K5 invariants plus lock consistency. Called as `run(args)`."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .arch import load_architecture
from .check import check_architecture, check_work
from .model import BlueprintError, Problem, Work
from .paths import contract_ids, find_project_root
from .settings import load_settings
from .work import load_work


def _lock_state(root: Path) -> tuple[list[str], bool, list[Problem]]:
    """The effective lock's frozen files, whether a lock is in force, and tree-vs-lock problems.

    Git and the lock reader are C06's (`melam.guard`); imported here, never at module import.
    """
    from melam.guard import gitio, lock

    problems: list[Problem] = []
    frozen: list[str] = []
    active = False
    try:
        effective = lock.effective_lock(str(root))
        if effective is not None:
            frozen, active = sorted(effective.lock.files), True
    except gitio.GitError:
        pass  # not a git checkout: no lock is in force on main
    except (lock.LockError, OSError, ValueError) as exc:
        problems.append(Problem("LOCK", "BASELINE.lock", f"cannot read the lock on main ({exc})"))
    try:
        tree = lock.read_tree_lock(str(root))
        if tree is not None:
            problems += [
                Problem("LOCK", "BASELINE.lock", m) for m in lock.tree_problems(str(root), tree)
            ]
    except (lock.LockError, OSError) as exc:
        problems.append(Problem("LOCK", "BASELINE.lock", str(exc)))
    return frozen, active, problems


def _plan_conflicts(work: Work, contracts: set[str]) -> list[Problem]:
    """K1 rule 6, from C02's conflicts. Cycles and unknown ids are reported by rules 2 and 3."""
    from melam.plan import PlanError, compute_plan

    try:
        plan = compute_plan(work, contracts)
    except PlanError:
        return []
    return [
        Problem("K1.6", c.a, f"wave {c.wave}: {c.a} and {c.b} both own {c.path}")
        for c in plan.conflicts
    ]


def run(args: argparse.Namespace) -> int:
    root: Path | None = getattr(args, "root", None) or find_project_root(Path.cwd())
    if root is None:
        print("melam check: not inside a Melam project (no melam.toml or blueprint/); cd to its "
              "root", file=sys.stderr)
        return 2
    try:
        work = load_work(root / "blueprint" / "work.toml")
        arch = load_architecture(root / "blueprint" / "architecture" / "architecture.toml")
        contracts = contract_ids(root)
        frozen, active, problems = _lock_state(root)
        problems += check_work(work, contract_ids=contracts, frozen=frozen, frozen_active=active)
        problems += _plan_conflicts(work, contracts)
        problems += check_architecture(arch, contract_ids=contracts)
        try:
            load_settings(root / "melam.toml")
        except BlueprintError as exc:
            if exc.code != 1:
                raise
            problems.append(Problem("K5", "melam.toml", exc.message))
    except BlueprintError as exc:
        print(f"melam check: {exc.message}", file=sys.stderr)
        return exc.code
    for warning in work.warnings:
        print(f"melam check: warning: {warning}", file=sys.stderr)
    if problems:
        for problem in sorted(problems):
            print(f"melam check: {problem}", file=sys.stderr)
        return 1
    print(f"melam check: ok ({len(work.wps)} work packages, {len(work.gates)} gates, "
          f"{len(contracts)} contracts)")
    return 0
