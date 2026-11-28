"""Regenerate a committed generated file in memory, to spot hand edits (metric 4).

Only ROADMAP.md has a generator today (the C02 renderer; until `melam plan` lands, the
project's scripts/dev/scratch_check.py). A file with no generator is reported, never guessed.
ROADMAP.md is rendered with an empty event state, and the State column and the "Ready now" line
are left out of the comparison: they follow the event log, not a person's edits.
"""

from __future__ import annotations

import importlib.util
import re
import tomllib
from pathlib import Path
from typing import Any

ROADMAP = "ROADMAP.md"
_SCRATCH = Path("scripts") / "dev" / "scratch_check.py"
_LAST_CELL = re.compile(r"\|[^|]*\|\s*$")


def _scratch_module(root: Path) -> Any | None:
    path = root / _SCRATCH
    if not path.is_file():
        return None
    try:
        spec = importlib.util.spec_from_file_location("_melam_retro_scratch_check", path)
        if spec is None or spec.loader is None:
            return None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    except (Exception, SystemExit):
        return None
    return mod


def _lanes_max(root: Path) -> int:
    try:
        data = tomllib.loads((root / "melam.toml").read_text(encoding="utf-8"))
        return int(data.get("lanes", {}).get("max", 4))
    except (OSError, ValueError):
        return 4


def regenerate(root: Path, relpath: str) -> str | None:
    """The file's text as its generator would write it now, or None when there is no generator."""
    if relpath != ROADMAP:
        return None
    mod = _scratch_module(root)
    if mod is None:
        return None
    try:
        project, items = mod.load(root)
        result = mod.plan(items, _lanes_max(root), {})
        text = mod.roadmap(project, items, result, {})
    except (Exception, SystemExit):
        return None
    return str(text).replace("\r\n", "\n")


def normalize(relpath: str, text: str) -> str:
    """Drop what legitimately follows the event log, so only hand edits remain different."""
    text = text.replace("\r\n", "\n")
    if relpath != ROADMAP:
        return text
    kept = [ln for ln in text.split("\n") if not ln.startswith("- **Ready now:**")]
    return "\n".join(_LAST_CELL.sub("|", ln) if ln.startswith("|") else ln for ln in kept)
