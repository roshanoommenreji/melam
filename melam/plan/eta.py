"""The ETA (K2 rule 6): lane hours per wave."""

from __future__ import annotations

from collections.abc import Mapping

from melam.blueprint.model import Work

from .model import Eta, PlanError, Wave

DEFAULT_HOURS: dict[str, int] = {"S": 1, "M": 3, "L": 6}


def estimate(
    work: Work, waves: list[Wave], lanes_max: int, hours_per_size: Mapping[str, int]
) -> Eta:
    """A wave takes the sum of its WPs' hours divided by min(lanes_max, WP count), rounded up.
    Gates add nothing, and a wave with no WPs costs 0. The total is the sum over waves."""
    size = {w.id: w.size for w in work.wps}
    per_wave: list[int] = []
    for wave in waves:
        members = [size[i] for i in wave.items if i in size]
        if not members:
            per_wave.append(0)
            continue
        missing = sorted({s for s in members if s not in hours_per_size})
        if missing:
            raise PlanError(f"no hours for size {', '.join(missing)}")
        hours = sum(hours_per_size[s] for s in members)
        lanes = min(lanes_max, len(members))
        per_wave.append(-(-hours // lanes))  # ceiling division
    return Eta(
        lanes_max=lanes_max,
        hours_per_size=dict(hours_per_size),
        wave_hours=tuple(per_wave),
        total_hours=sum(per_wave),
    )
