"""Fold the log into one state per id (K3 table). Append order decides, not `ts`."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from .model import Event

STATE_OF = {
    "started": "running",
    "unblocked": "running",
    "pr_opened": "review",
    "blocked": "blocked",
    "merged": "merged",
    "done": "done",
    "dropped": "dropped",
    "gate_passed": "passed",
    "acr_opened": "open",
    "acr_merged": "approved",
    "acr_closed": "rejected",
}
DONE_STATES = frozenset({"merged", "done", "passed"})


@dataclass(frozen=True)
class IdState:
    state: str
    since: str  # `ts` of the event that set the state
    by: str
    ref: str
    note: str
    pr: str  # the latest `#n` ref seen on a `pr_opened` for this id, else ""


def lane_done_is_early(e: Event, current: IdState | None) -> bool:
    """K4: a lane's `done` records nothing while its PR is open and not yet merged."""
    return (
        e.event == "done"
        and e.by.startswith("lane:")
        and current is not None
        and current.state == "review"
    )


def fold(events: Iterable[Event]) -> dict[str, IdState]:
    out: dict[str, IdState] = {}
    prs: dict[str, str] = {}
    for e in events:
        if e.event == "pr_opened" and e.ref.startswith("#"):
            prs[e.id] = e.ref
        state = STATE_OF.get(e.event)
        if state is None or lane_done_is_early(e, out.get(e.id)):
            continue
        out[e.id] = IdState(state, e.ts, e.by, e.ref, e.note, prs.get(e.id, ""))
    return out


def state_map(folded: Mapping[str, IdState], ids: Iterable[str] = ()) -> dict[str, str]:
    """Plain `id -> state`; ids passed in with no events are `todo`."""
    out = {k: v.state for k, v in folded.items()}
    for i in ids:
        out.setdefault(i, "todo")
    return out
