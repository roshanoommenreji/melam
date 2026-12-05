"""`melam plan [--json] [--lanes N] [--write]` (K6). Called by `melam.cli` as `run(args)`."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from melam.blueprint.model import BlueprintError
from melam.blueprint.paths import contract_ids, find_project_root
from melam.blueprint.settings import load_settings
from melam.blueprint.work import load_work
from melam.render.text import RenderError

from .model import Plan, PlanError
from .parallelism import parallelism_warning
from .plan import compute_plan, to_json
from .roadmap import write_roadmap
from .states import read_states


def _fail(message: str, code: int) -> int:
    print(f"melam plan: {message}", file=sys.stderr)
    return code


def _summary(plan: Plan) -> str:
    lines = [
        f"{len(plan.waves)} waves, width {plan.width}, "
        f"ETA {plan.eta.total_hours} h with {plan.eta.lanes_max} lanes",
        "critical path: " + " > ".join(plan.critical_path),
        "conflicts: " + (
            "; ".join(f"wave {c.wave} {c.a} and {c.b} both own {c.path}" for c in plan.conflicts)
            or "none"
        ),
        "ready: " + (", ".join(plan.ready) or "none"),
    ]
    lines += [f"wave {w.index}: {', '.join(w.items)}" for w in plan.waves]
    return "\n".join(lines)


def run(args: argparse.Namespace) -> int:
    root: Path | None = getattr(args, "root", None) or find_project_root(Path.cwd())
    if root is None:
        return _fail("not inside a Melam project (no melam.toml or blueprint/); cd to its root", 2)
    lanes: int | None = args.lanes
    try:
        if lanes is None:
            settings_file = root / "melam.toml"
            lanes = load_settings(settings_file).lanes_max if settings_file.is_file() else 4
        if not 1 <= lanes <= 8:
            return _fail(f"--lanes must be from 1 to 8, not {lanes}", 2)
        work = load_work(root / "blueprint" / "work.toml")
        states, skipped = read_states(root)
        plan = compute_plan(work, contract_ids(root), states, lanes_max=lanes)
        notes: list[str] = []
        if args.write:
            changed = write_roadmap(root / "ROADMAP.md", plan, work, states)
            notes.append("wrote ROADMAP.md" if changed else "ROADMAP.md is up to date, no change")
    except BlueprintError as exc:
        return _fail(exc.message, exc.code)
    except (PlanError, RenderError) as exc:
        return _fail(str(exc), 1)
    if skipped:
        notes.append(f"skipped {skipped} malformed event lines")
    if args.json:
        sys.stdout.write(to_json(plan))
        for note in notes:
            print(f"melam plan: {note}", file=sys.stderr)
    else:
        print(_summary(plan))
        warning = parallelism_warning(plan, work)
        if warning:
            print(warning)
        for note in notes:
            print(note)
    return 0
