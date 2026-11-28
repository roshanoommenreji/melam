"""Waves: Kahn layers over `needs` (K2 rule 1)."""

from __future__ import annotations

from collections import Counter

from melam.blueprint.model import Work

from .model import PlanError, Wave


def node_needs(work: Work, contract_ids: set[str]) -> dict[str, list[str]]:
    """Id to its WP and gate needs. A contract id with a file adds no edge (K2 rule 1)."""
    ids = work.item_ids()
    dupes = sorted(i for i, n in Counter(ids).items() if n > 1)
    if dupes:
        raise PlanError(f"id used more than once: {', '.join(dupes)}")
    known = set(ids)
    out: dict[str, list[str]] = {}
    for item in work.items():
        deps: list[str] = []
        for need in item.needs:
            if need in known:
                deps.append(need)
            elif need not in contract_ids:
                raise PlanError(f"{item.id} needs unknown '{need}'")
        out[item.id] = deps
    return out


def compute_waves(work: Work, contract_ids: set[str]) -> list[Wave]:
    """Every WP and gate in exactly one wave: one more than the highest wave among its needs."""
    needs = node_needs(work, contract_ids)
    placed: dict[str, int] = {}
    layer = 1
    remaining = set(needs)
    while remaining:
        ready = sorted(n for n in remaining if all(d in placed for d in needs[n]))
        if not ready:
            raise PlanError("needs form a cycle among " + ", ".join(sorted(remaining)))
        for n in ready:
            placed[n] = layer
        remaining -= set(ready)
        layer += 1
    return [
        Wave(index=i, items=tuple(sorted(n for n, w in placed.items() if w == i)))
        for i in range(1, layer)
    ]
