"""`owns` conflicts between WPs in the same wave (K2 rule 4, K1 rule 4)."""

from __future__ import annotations

from melam.blueprint.model import Work
from melam.blueprint.paths import owns_overlap

from .model import Conflict, Wave


def find_conflicts(work: Work, waves: list[Wave]) -> list[Conflict]:
    """One record per pair, with `path` the shorter overlapping prefix as authored (the
    lexicographically smallest when a pair overlaps in several places). Sorted by (wave, a, b)."""
    owns = {w.id: w.owns for w in work.wps}
    found: list[Conflict] = []
    for wave in waves:
        wps = [i for i in wave.items if i in owns]
        for x, a in enumerate(wps):
            for b in wps[x + 1:]:
                paths = [
                    pa if len(pa) <= len(pb) else pb
                    for pa in owns[a]
                    for pb in owns[b]
                    if owns_overlap(pa, pb) is not None
                ]
                if paths:
                    found.append(Conflict(wave=wave.index, a=a, b=b, path=min(paths)))
    return found
