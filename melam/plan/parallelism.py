"""Low-parallelism warning (pilot finding 4): plain output only, never part of the K2 JSON."""

from __future__ import annotations

from melam.blueprint.model import Work

from .model import Plan


def parallelism_warning(plan: Plan, work: Work) -> str | None:
    """One line when runnable work packages per wave average below 2, else None.

    Gates are not runnable lanes, so only work packages count; every wave counts in the divisor.
    """
    if not plan.waves:
        return None
    wp_ids = {w.id for w in work.wps}
    runnable = sum(1 for wave in plan.waves for item in wave.items if item in wp_ids)
    average = runnable / len(plan.waves)
    if average >= 2:
        return None
    return (
        f"warning: only {average:.1f} runnable lanes per wave on average (below 2); "
        "serial path: " + " > ".join(plan.critical_path)
    )
