"""Write `ROADMAP.md` from a plan (C02 behaviour 8). The text itself comes from C03."""

from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path

from melam.blueprint.model import Work
from melam.render.markdown import roadmap_markdown

from .model import Plan


def roadmap_text(plan: Plan, work: Work, states: Mapping[str, str] | None = None) -> str:
    titles = {i.id: i.title for i in work.items()}
    sizes = {w.id: w.size for w in work.wps}
    return roadmap_markdown(plan.to_dict(), titles, sizes, states, project=work.project.name)


def write_roadmap(
    path: Path, plan: Plan, work: Work, states: Mapping[str, str] | None = None
) -> bool:
    """Generate the file whole, never patch it. Returns True when the file changed.

    The text goes to a temp file next to `path` and is renamed over it, and only when it differs
    from what is there (so a second run changes nothing, not even the modified time).
    """
    data = roadmap_text(plan, work, states).encode("utf-8")
    try:
        if path.read_bytes() == data:
            return False
    except FileNotFoundError:
        pass
    temp = path.with_name(path.name + ".tmp")
    temp.write_bytes(data)
    os.replace(temp, path)
    return True
