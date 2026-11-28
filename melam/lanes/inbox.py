"""Everything that waits on Roshan, in merge order (K6 `melam inbox`).

Order: ACR PRs first (red), then gates that are ready, then PRs in merge order, then lane
questions. Built on folded events; `prs` (from `gh`) only enriches it and adds ACR PRs.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from typing import Any

from melam.blueprint.model import Work
from melam.events import DONE_STATES, IdState

from .model import REQUIRED_CHECKS, InboxItem, PrInfo
from .order import merge_order

_ACR_BRANCH = re.compile(r"^acr/(ACR-\d{3})", re.IGNORECASE)
_WP_BRANCH = re.compile(r"^wp/(WP-\d{2,3})(?:-|$)")
_FAIL = ("failure", "fail", "failed", "error", "timed_out", "cancelled", "startup_failure")


def _acr_items(folded: Mapping[str, IdState], prs: Sequence[PrInfo] | None) -> list[InboxItem]:
    ids = {i for i, s in folded.items() if i.startswith("ACR-") and s.state == "open"}
    by_pr: dict[str, PrInfo] = {}
    for listed in prs or ():
        m = _ACR_BRANCH.match(listed.branch)
        if m:
            acr_id = m.group(1).upper()
            by_pr[acr_id] = listed
            if folded.get(acr_id) is None or folded[acr_id].state == "open":
                ids.add(acr_id)
    out: list[InboxItem] = []
    for acr_id in sorted(ids):
        p = by_pr.get(acr_id)
        known = folded.get(acr_id)
        ref = f"#{p.number}" if p else (known.ref if known and known.ref.startswith("#") else "")
        title = p.title if p else ""
        out.append(InboxItem("acr", acr_id, title, ref, "ACR: architecture change; merge between "
                             "waves", red=True))
    return out


def _gate_items(work: Work, plan: Mapping[str, Any], folded: Mapping[str, IdState]
                ) -> list[InboxItem]:
    ready = set(plan.get("ready", []))
    out = []
    for g in sorted(work.gates, key=lambda g: g.id):
        if g.id in ready and folded.get(g.id) is None:
            needs = ", ".join(g.needs) or "nothing"
            out.append(InboxItem("gate", g.id, g.title, "", f"ready: needs met ({needs})"))
    return out


def _ci_note(pr: PrInfo | None) -> str:
    if pr is None:
        return ""
    lowered = {k.lower(): v.lower() for k, v in pr.checks.items()}
    failing = [f"{name} fail" for name in REQUIRED_CHECKS if lowered.get(name, "") in _FAIL]
    return "; CI: " + ", ".join(failing) if failing else ""


def _find_pr(prs: Sequence[PrInfo] | None, wp_id: str, ref: str) -> PrInfo | None:
    for p in prs or ():
        m = _WP_BRANCH.match(p.branch)
        if (m and m.group(1) == wp_id) or (ref and f"#{p.number}" == ref):
            return p
    return None


def _pr_items(work: Work, folded: Mapping[str, IdState], prs: Sequence[PrInfo] | None
              ) -> list[InboxItem]:
    in_review = [w for w in work.wps if folded.get(w.id) and folded[w.id].state == "review"]
    done = {i for i, s in folded.items() if s.state in DONE_STATES}
    by_id = {w.id: w for w in in_review}
    out: list[InboxItem] = []
    for o in merge_order(in_review, done):
        ref = folded[o.id].pr or folded[o.id].ref
        detail = o.reason + _ci_note(_find_pr(prs, o.id, ref))
        out.append(InboxItem("pr", o.id, by_id[o.id].title, ref, detail))
    return out


def _question_items(work: Work, folded: Mapping[str, IdState]) -> list[InboxItem]:
    return [
        InboxItem("question", w.id, w.title, "", folded[w.id].note or "blocked, no note")
        for w in sorted(work.wps, key=lambda w: w.id)
        if folded.get(w.id) and folded[w.id].state == "blocked"
    ]


def build_inbox(
    work: Work,
    plan: Mapping[str, Any],
    folded: Mapping[str, IdState],
    prs: Sequence[PrInfo] | None,
) -> list[InboxItem]:
    """The ordered inbox. `prs` is None when `gh` could not be asked."""
    return [
        *_acr_items(folded, prs),
        *_gate_items(work, plan, folded),
        *_pr_items(work, folded, prs),
        *_question_items(work, folded),
    ]


def _line(n: int, i: InboxItem) -> str:
    ref = f" ({i.ref})" if i.ref else ""
    title = f" {i.title}" if i.title else ""
    if i.kind == "acr":
        return f"{n}. RED {i.id}{ref}{title} - {i.detail}"
    if i.kind == "gate":
        return f"{n}. gate {i.id}:{title} - {i.detail}"
    if i.kind == "pr":
        return f"{n}. merge {i.id}{ref}:{title} - {i.detail}"
    return f"{n}. question {i.id}:{title} - {i.detail}"


def format_inbox(items: Sequence[InboxItem], note: str) -> str:
    lines = [note] if note else []
    if not items:
        lines.append("nothing is waiting on Roshan")
    lines += [_line(n, i) for n, i in enumerate(items, start=1)]
    return "\n".join(lines)
