"""The ROADMAP mirror: render `ROADMAP.md` with the plan engine and write it only if it differs.

The engine (WP-10: `melam.plan`, `melam.render`, `melam.blueprint`) is imported lazily, so a repo
without it still syncs Jira and Confluence. A `Renderer` is any callable that turns the repo root
into the whole text of `ROADMAP.md`; tests pass a fake.
"""

from __future__ import annotations

import os
import tempfile
from collections.abc import Callable
from importlib import import_module
from pathlib import Path
from typing import Any

from . import plan as repo_plan
from .errors import MirrorError

Renderer = Callable[[Path], str]
TARGET = "ROADMAP.md"


class EngineMissing(Exception):
    """The plan engine cannot be imported (WP-10 is not merged yet)."""


class EngineMismatch(Exception):
    """The plan engine is there but is not shaped as C01, C02 and C03 describe."""


def engine_render(repo: Path) -> str:
    """Render ROADMAP.md through C02's `write_roadmap`, into a scratch folder (nothing in the
    repo is touched). Raises EngineMissing or EngineMismatch, or MirrorError if the engine
    refuses the input."""
    try:
        blueprint_work = import_module("melam.blueprint.work")
        blueprint_check = import_module("melam.blueprint.check")
        blueprint_settings = import_module("melam.blueprint.settings")
        plan_mod = import_module("melam.plan.plan")
        roadmap_mod = import_module("melam.plan.roadmap")
    except ImportError as exc:
        raise EngineMissing(str(exc)) from None
    states, _ = repo_plan.fold_events(repo / ".melam" / "events.jsonl")
    try:
        work: Any = blueprint_work.load_work(repo / "blueprint" / "work.toml")
        ids: Any = blueprint_check.contract_ids(repo)
        settings: Any = blueprint_settings.load_settings(repo / "melam.toml")
        lanes = getattr(getattr(settings, "lanes", None), "max", None)
        result: Any = plan_mod.compute_plan(work, ids, states, lanes if lanes else 4)
        with tempfile.TemporaryDirectory() as scratch:
            path = Path(scratch) / TARGET
            roadmap_mod.write_roadmap(path, result, work, states)
            return path.read_text(encoding="utf-8")
    except (AttributeError, TypeError):
        raise EngineMismatch from None
    except (OSError, ValueError, KeyError) as exc:
        raise MirrorError(f"ROADMAP could not be rendered ({type(exc).__name__}).") from None
    except Exception as exc:  # the engine's own BlueprintError / PlanError: one plain line
        if type(exc).__module__.startswith("melam."):
            raise MirrorError(f"ROADMAP could not be rendered: {exc}") from None
        raise


def _same(a: str, b: str) -> bool:
    return a.replace("\r\n", "\n") == b.replace("\r\n", "\n")


def step(repo: Path, *, apply: bool, render: Renderer, out: Callable[[str], None]) -> int:
    """Run the ROADMAP half. Returns the number of changes (written, or pending in a dry run)."""
    try:
        want = render(repo)
    except EngineMissing:
        out("ROADMAP: skipped (plan engine WP-10 not merged yet)")
        return 0
    except EngineMismatch:
        out("ROADMAP: skipped (plan engine does not match C02/C03)")
        return 0
    target = repo / TARGET
    try:
        have = target.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        have = None
    except (OSError, UnicodeDecodeError):
        raise MirrorError(f"Could not read {TARGET}.", 2) from None
    if have is not None and _same(have, want):
        out("ROADMAP: unchanged")
        return 0
    if not apply:
        out("ROADMAP: 1 change pending (ROADMAP.md differs from the plan)")
        return 1
    _write(target, want)
    out("ROADMAP: written")
    return 1


def _write(target: Path, text: str) -> None:
    """Temp file in the same folder, then rename: a half-written ROADMAP is never left behind."""
    fd, tmp = tempfile.mkstemp(prefix=".ROADMAP-", suffix=".tmp", dir=target.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        os.replace(tmp, target)
    except OSError:
        Path(tmp).unlink(missing_ok=True)
        raise MirrorError(f"Could not write {TARGET}.", 2) from None
