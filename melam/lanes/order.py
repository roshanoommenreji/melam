"""Suggest the merge order of open PRs (C05 behaviour 5, K4).

ACR PRs are not here: they land between waves and the inbox lists them first.
"""

from __future__ import annotations

from collections.abc import Iterable

from melam.blueprint.model import WorkPackage

from .model import OrderedPr

_RISK = {"low": 0, "high": 1}
_SIZE = {"S": 0, "M": 1, "L": 2}


def _key(w: WorkPackage) -> tuple[int, int, str]:
    return (_RISK[w.risk], _SIZE[w.size], w.id)


def _why(
    pick: WorkPackage, rest: list[WorkPackage], open_ids: set[str], done: set[str], held: int
) -> str:
    waited = sorted(n for n in pick.needs if n in open_ids or n in done)
    if not rest:
        if waited:
            return "dependency order: after " + ", ".join(waited)
        return "others wait for it" if held else "only PR left"
    runner = min(rest, key=_key)
    if _RISK[pick.risk] != _RISK[runner.risk]:
        return f"lower risk first ({pick.risk} before {runner.risk})"
    if _SIZE[pick.size] != _SIZE[runner.size]:
        return f"smaller first (size {pick.size} before {runner.size})"
    return "same risk and size; lowest id first"


def merge_order(open_wps: Iterable[WorkPackage], done: set[str]) -> list[OrderedPr]:
    """Dependency order, then lower risk, then smaller size, then id. Reasons name the rule.

    A WP is available once every need that is itself open has been placed. Needs that are done,
    or unknown here, never hold a PR back. A cycle among open PRs is broken by the same sort key.
    """
    pending = {w.id: w for w in open_wps}
    open_ids = set(pending)
    placed: set[str] = set()
    out: list[OrderedPr] = []
    while pending:
        available = [w for w in pending.values() if all(n in placed or n not in open_ids
                                                        for n in w.needs)]
        cycle = not available
        pool = available or list(pending.values())
        pick = min(pool, key=_key)
        rest = [w for w in pool if w.id != pick.id]
        reason = "cycle among open PRs; lowest id first" if cycle else _why(
            pick, rest, open_ids, done, len(pending) - 1 - len(rest))
        out.append(OrderedPr(pick.id, len(out) + 1, reason))
        placed.add(pick.id)
        del pending[pick.id]
    return out
