"""Regenerate a committed generated file in memory, to spot hand edits (metric 4).

Only ROADMAP.md has a generator today: the C02 plan engine and the C03 renderer, the same code
`melam plan --write` uses. A file with no generator is reported, never guessed.
ROADMAP.md is rendered with an empty event state, and the State column and the "Ready now" line
are left out of the comparison: they follow the event log, not a person's edits.
"""

from __future__ import annotations

import re
from pathlib import Path

from melam.blueprint.paths import contract_ids
from melam.blueprint.settings import load_settings
from melam.blueprint.work import load_work
from melam.plan import compute_plan
from melam.plan.roadmap import roadmap_text

ROADMAP = "ROADMAP.md"
_STATE_TAG = re.compile(r"(\((?:[SML]|gate)), [a-z-]+\)")


def _lanes_max(root: Path) -> int:
    settings = root / "melam.toml"
    try:
        return load_settings(settings).lanes_max if settings.is_file() else 4
    except Exception:  # a broken melam.toml is reported by `melam check`, not here
        return 4


def regenerate(root: Path, relpath: str) -> str | None:
    """The file's text as its generator would write it now, or None when there is no generator."""
    if relpath != ROADMAP:
        return None
    try:
        work = load_work(root / "blueprint" / "work.toml")
        plan = compute_plan(work, contract_ids(root), {}, lanes_max=_lanes_max(root))
        text = roadmap_text(plan, work, {})
    except Exception:  # no readable blueprint means no generator for this project
        return None
    return text.replace("\r\n", "\n")


def normalize(relpath: str, text: str) -> str:
    """Drop what legitimately follows the event log, so only hand edits remain different."""
    text = text.replace("\r\n", "\n")
    if relpath != ROADMAP:
        return text
    kept = [ln for ln in text.split("\n") if not ln.startswith("- **Ready now:**")]
    return "\n".join(_STATE_TAG.sub(r"\1)", ln) if ln.startswith("|") else ln for ln in kept)
