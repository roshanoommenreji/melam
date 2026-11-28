"""Pick the WPs to start now (C05 behaviour 1)."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from melam.blueprint.model import Work, WorkPackage
from melam.blueprint.paths import owns_overlap


def _clash(a: WorkPackage, b: WorkPackage) -> bool:
    return any(owns_overlap(x, y) is not None for x in a.owns for y in b.owns)


def select_lanes(
    plan: Mapping[str, Any], work: Work, states: Mapping[str, str], lanes_max: int
) -> list[str]:
    """WP ids to start, as many as there are free lanes.

    Candidates are the plan's ready WPs still in state `todo` (K2's ready set also lists running
    ones). Critical-path members go first, then the lower id. A candidate is skipped when its
    `owns` overlap a running WP or one already chosen.
    """
    by_id = {w.id: w for w in work.wps}
    running = [by_id[i] for i, s in states.items() if s == "running" and i in by_id]
    free = lanes_max - sum(1 for s in states.values() if s == "running")
    ready = plan.get("ready", [])
    critical = set(plan.get("critical_path", []))
    candidates = sorted(
        (i for i in ready if i in by_id and states.get(i, "todo") == "todo"),
        key=lambda i: (i not in critical, i),
    )
    chosen: list[WorkPackage] = []
    for wp_id in candidates:
        if len(chosen) >= free:
            break
        wp = by_id[wp_id]
        if any(_clash(wp, other) for other in (*running, *chosen)):
            continue
        chosen.append(wp)
    return [w.id for w in chosen]
