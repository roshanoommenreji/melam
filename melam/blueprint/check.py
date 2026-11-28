"""The K1 invariants as pure checks. They return `Problem`s sorted by (code, subject)."""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Iterable

from .model import Architecture, BlueprintError, Problem, Work
from .paths import norm_owns, owns_overlap
from .work import COMPONENT, GATE_ID, WP_ID

# K1 rule 5: always frozen once a lock is in force, besides the files the lock lists.
FROZEN_ROOTS = (
    "blueprint/BASELINE.lock",
    "blueprint/architecture/",
    "blueprint/contracts/",
    "melam/guard/",
)
NODE_KINDS = ("actor", "component", "store", "guard", "external", "executor")
EDGE_KINDS = ("data", "control", "write")
STEP_KINDS = ("call", "return", "write", "self")
_CONTRACT = re.compile(r"^K\d+$")
_UNSAFE = (
    ("://", "an address"),
    ("@", "an email or handle"),
    (".atlassian", "a site name"),
    ("ATATT", "an Atlassian token"),
    ("ghp_", "a GitHub token"),
)
_TWELVE_DIGITS = re.compile(r"\d{12}")


def _inception_wps(work: Work) -> set[str]:
    """K1 rule 5's exception: every WP that a gate of kind `plan` needs, directly or through other
    WPs. They wrote the frozen files before the first lock existed, so they stay valid."""
    by_id = {w.id: w for w in work.wps}
    seen: set[str] = set()
    todo = [n for g in work.gates if g.kind == "plan" for n in g.needs]
    while todo:
        n = todo.pop()
        if n in by_id and n not in seen:
            seen.add(n)
            todo.extend(by_id[n].needs)
    return seen


def _cycle_members(needs: dict[str, list[str]]) -> list[str]:
    """Nodes left after Kahn's algorithm, trimmed to those on or between cycles."""
    indeg = {n: sum(1 for d in deps if d in needs) for n, deps in needs.items()}
    queue = [n for n, d in indeg.items() if d == 0]
    users: dict[str, list[str]] = defaultdict(list)
    for n, deps in needs.items():
        for d in deps:
            if d in needs:
                users[d].append(n)
    placed: set[str] = set()
    while queue:
        n = queue.pop()
        placed.add(n)
        for u in users[n]:
            indeg[u] -= 1
            if indeg[u] == 0:
                queue.append(u)
    left = {n for n in needs if n not in placed}
    changed = True
    while changed:  # drop nodes that nothing in the leftover set needs (downstream tails)
        changed = False
        for n in sorted(left):
            if not any(n in needs[o] for o in left if o != n) and n not in needs[n]:
                left.discard(n)
                changed = True
    return sorted(left)


def check_work(
    work: Work,
    *,
    contract_ids: set[str],
    frozen: Iterable[str] = (),
    frozen_active: bool = True,
) -> list[Problem]:
    """K1 invariants 1-5 and 7-9. Invariant 6 needs the plan, so the CLI adds it from C02.

    `frozen` is the file list of the effective lock; `frozen_active` is False when no lock is in
    force on main (Inception), when nothing is frozen yet.
    """
    problems: list[Problem] = []
    ids = work.item_ids()
    known = set(ids)

    for iid in sorted({i for i in ids if ids.count(i) > 1}):
        problems.append(Problem("K1.1", iid, "id is used more than once across wp and gate"))
    for w in work.wps:
        if not WP_ID.match(w.id):
            problems.append(Problem("K1.1", w.id, f"id does not match {WP_ID.pattern}"))
        if w.component and not COMPONENT.match(w.component):
            problems.append(Problem("K1.1", w.id, f"component {w.component!r} is not C<nn>"))
    for g in work.gates:
        if not GATE_ID.match(g.id):
            problems.append(Problem("K1.1", g.id, f"id does not match {GATE_ID.pattern}"))

    items = work.items()
    graph: dict[str, list[str]] = {}
    for item in items:
        graph.setdefault(item.id, [])
        for need in item.needs:
            if need in known:
                graph[item.id].append(need)
            elif not (_CONTRACT.match(need) and need in contract_ids):
                problems.append(Problem("K1.2", item.id, f"needs unknown '{need}'"))
    members = _cycle_members(graph)
    if members:
        problems.append(Problem("K1.3", members[0], "needs cycle among " + ", ".join(members)))

    frozen_list = list(frozen) if frozen_active else []
    inception = _inception_wps(work)
    for w in work.wps:
        bad_entry = ""
        for entry in w.owns:
            try:
                norm_owns(entry)
            except BlueprintError as exc:
                problems.append(Problem("K1.4", w.id, exc.message))
                continue
            if not frozen_active or w.id in inception or bad_entry:
                continue
            if any(owns_overlap(entry, f) for f in (*FROZEN_ROOTS, *frozen_list)):
                bad_entry = entry
        if bad_entry:
            problems.append(Problem(
                "K1.5", w.id, f"owns {bad_entry!r}, which is frozen; change it through an ACR"))
        if not w.ac:
            problems.append(Problem("K1.8", w.id, "needs at least one acceptance criterion"))
        if "status" in w.forbidden:
            problems.append(Problem("K1.9", w.id, "status is never stored in work.toml"))
    for g in work.gates:
        for key in g.forbidden:
            if key == "status":
                problems.append(Problem("K1.9", g.id, "status is never stored in work.toml"))
            else:
                problems.append(Problem("K1.7", g.id, f"a gate has no {key}"))
    return sorted(problems)


def check_architecture(arch: Architecture, *, contract_ids: set[str]) -> list[Problem]:
    """The architecture.toml invariants (K1, second half). Codes are `A1` to `A6`."""
    problems: list[Problem] = []
    for name, view in arch.views.items():
        seen: set[str] = set()
        for node in view.nodes:
            where = f"{name}:{node.id}"
            if node.id in seen:
                problems.append(Problem("A1", where, f"duplicate node id '{node.id}'"))
            seen.add(node.id)
            if node.kind not in NODE_KINDS:
                problems.append(Problem("A6", where, f"node kind '{node.kind}' is not allowed"))
            if name == "system" and node.kind in ("component", "guard"):
                if not COMPONENT.match(node.sub):
                    problems.append(Problem("A3", where, "needs sub = \"C<nn>\""))
                if not node.owns:
                    problems.append(Problem("A3", where, "needs a non-empty owns"))
            for cid in (*node.provides, *node.uses):
                if cid not in contract_ids:
                    problems.append(Problem("A4", where, f"contract '{cid}' has no file"))
        for edge in view.edges:
            where = f"{name}:{edge.source}->{edge.target}"
            for end in (edge.source, edge.target):
                if end not in seen:
                    problems.append(Problem("A1", where, f"edge references unknown node '{end}'"))
            if edge.kind not in EDGE_KINDS:
                problems.append(Problem("A6", where, f"edge kind '{edge.kind}' is not allowed"))
    for flow in arch.flows:
        lane_ids = {lane[0] for lane in flow.lanes}
        for number, step in enumerate(flow.steps, start=1):
            where = f"flow:{flow.id}#{number}"
            for end in (step.source, step.target):
                if end not in lane_ids:
                    problems.append(Problem("A2", where, f"step uses '{end}', not a lane id"))
            if step.kind not in STEP_KINDS:
                problems.append(Problem("A6", where, f"step kind '{step.kind}' is not allowed"))
    for location, text in arch.strings:
        reason = next((why for mark, why in _UNSAFE if mark in text), "")
        if not reason and _TWELVE_DIGITS.search(text):
            reason = "a 12-digit account id"
        if reason:
            problems.append(Problem(
                "A5", location, f"string looks like {reason} or a secret; write $JIRA_SITE_URL"))
    return sorted(problems)
