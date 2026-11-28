"""The ready set (K2 rule 5)."""

from __future__ import annotations

from collections.abc import Mapping

from melam.blueprint.model import Work

from .model import Wave

DONE_STATES = frozenset({"merged", "done", "passed"})


def ready_set(work: Work, waves: list[Wave], states: Mapping[str, str] | None) -> list[str]:
    """Items in state `todo` (no event yet) whose WP and gate needs are all done.

    A WP is done when `merged` or `done`, a gate when `passed`; a `dropped` need is not done.
    Contract ids in `needs` are skipped. Without an event log this is wave 1.
    """
    state = states or {}
    ids = {i for wave in waves for i in wave.items}
    needs = {i.id: i.needs for i in work.items()}
    return sorted(
        i for i in ids
        if state.get(i, "todo") == "todo"
        and all(state.get(n) in DONE_STATES for n in needs[i] if n in ids)
    )
