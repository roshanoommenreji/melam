"""The critical path: the longest chain by weight (K2 rule 2)."""

from __future__ import annotations

from melam.blueprint.model import Work

from .model import Wave

WEIGHT = {"S": 1, "M": 2, "L": 3}


def critical_path(work: Work, waves: list[Wave]) -> list[str]:
    """S = 1, M = 2, L = 3, gate = 0. Ties go to the lower id. Listed from start to end."""
    weight = {w.id: WEIGHT[w.size] for w in work.wps} | {g.id: 0 for g in work.gates}
    needs = {i.id: sorted(n for n in i.needs if n in weight) for i in work.items()}
    best: dict[str, int] = {}
    prev: dict[str, str | None] = {}
    for wave in waves:
        for iid in wave.items:  # items are sorted by id; earlier waves are done first
            choice: str | None = None
            for dep in needs[iid]:  # sorted, so on a tie the lower id wins
                if choice is None or best[dep] > best[choice]:
                    choice = dep
            best[iid] = weight[iid] + (best[choice] if choice else 0)
            prev[iid] = choice
    if not best:
        return []
    end = min(best, key=lambda i: (-best[i], i))
    path = [end]
    while (before := prev[path[-1]]) is not None:
        path.append(before)
    path.reverse()
    return path
