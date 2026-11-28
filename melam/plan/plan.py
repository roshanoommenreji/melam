"""The whole K2 plan result, and its deterministic JSON."""

from __future__ import annotations

import json
from collections.abc import Mapping

from melam.blueprint.model import Work

from .conflicts import find_conflicts
from .critical import critical_path
from .eta import DEFAULT_HOURS, estimate
from .model import Plan, PlanError
from .ready import ready_set
from .waves import compute_waves


def compute_plan(
    work: Work,
    contract_ids: set[str],
    states: Mapping[str, str] | None = None,
    lanes_max: int = 4,
    hours_per_size: Mapping[str, int] | None = None,
) -> Plan:
    if not 1 <= lanes_max <= 8:
        raise PlanError(f"lanes must be from 1 to 8, not {lanes_max}")
    waves = compute_waves(work, contract_ids)
    is_wp = {w.id for w in work.wps}
    return Plan(
        waves=tuple(waves),
        critical_path=tuple(critical_path(work, waves)),
        width=max((sum(1 for i in w.items if i in is_wp) for w in waves), default=0),
        conflicts=tuple(find_conflicts(work, waves)),
        ready=tuple(ready_set(work, waves, states)),
        eta=estimate(work, waves, lanes_max, hours_per_size or DEFAULT_HOURS),
    )


def to_json(plan: Plan) -> str:
    """Sorted keys, 2-space indent, one trailing newline: the same input gives the same bytes."""
    return json.dumps(plan.to_dict(), indent=2, sort_keys=True) + "\n"
