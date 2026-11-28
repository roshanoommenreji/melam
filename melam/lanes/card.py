"""The merge card for one PR (contract K4, C05 behaviour 4): Markdown, built from data."""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

from melam.blueprint.model import Work, WorkPackage
from melam.blueprint.paths import path_in_owns

from .model import REQUIRED_CHECKS, CardContext, PrInfo

TICK, CROSS = "✓", "✗"
_EVIDENCE_HEAD = re.compile(r"^##\s+Evidence\s*$", re.IGNORECASE)
_AC_LINE = re.compile(r"^\s*(?:[-*]\s*)?(?:\[[ xX]\]\s*)?\**AC(\d+)\**\s*[:.]\s*(.+?)\s*$")
_PASS = ("success", "pass", "passed")
_FAIL = ("failure", "fail", "failed", "error", "timed_out", "cancelled", "startup_failure")


def parse_evidence(body: str) -> dict[int, str]:
    """`AC<n>: evidence` lines inside the PR body's `## Evidence` section."""
    found: dict[int, str] = {}
    inside = False
    for line in body.replace("\r\n", "\n").split("\n"):
        if line.startswith("## "):
            inside = bool(_EVIDENCE_HEAD.match(line.strip()))
        elif inside:
            m = _AC_LINE.match(line)
            if m:
                found.setdefault(int(m.group(1)), m.group(2))
    return found


def _cell(text: str) -> str:
    return text.replace("|", "\\|")


def _ci_rows(checks: Mapping[str, str]) -> list[str]:
    lowered = {k.lower(): v.lower() for k, v in checks.items()}
    rows = ["| Check | Result |", "|---|---|"]
    for name in REQUIRED_CHECKS:
        value = lowered.get(name, "")
        result = "pass" if value in _PASS else "fail" if value in _FAIL else "not reported"
        rows.append(f"| {name} | {result} |")
    return rows


def _graph_impact(graph: Mapping[str, Any], wp_id: str) -> list[str] | None:
    """Affected WPs, components and contracts from K7, or None when the graph cannot be read."""
    try:
        types = {n["id"]: n["type"] for n in graph["nodes"]}
        edges = [(e["from"], e["to"], e["type"]) for e in graph["edges"]]
    except (KeyError, TypeError):
        return None
    dependants: list[str] = []
    frontier = [wp_id]
    while frontier:
        here = frontier.pop()
        for src, dst, kind in edges:
            if dst == here and kind == "needs" and src not in dependants and src != wp_id:
                dependants.append(src)
                frontier.append(src)
    touched = sorted({dst for src, dst, _ in edges
                      if src == wp_id and types.get(dst) in ("component", "contract")})
    out = [f"- Needed by: {', '.join(sorted(dependants)) or 'nothing'}"]
    out.append(f"- Components and contracts: {', '.join(touched) or 'none'}")
    return out


def _work_impact(wp: WorkPackage, work: Work) -> list[str]:
    needed_by = sorted(i.id for i in work.items() if wp.id in i.needs)
    return [
        f"- Needed by: {', '.join(needed_by) or 'nothing'}",
        f"- Component: {wp.component or 'none'}",
    ]


def _impact(wp: WorkPackage | None, work: Work, ctx: CardContext) -> list[str]:
    if wp is None:
        return ["- An ACR changes frozen files: every WP that reads them is affected. "
                "Read the ACR file's impact section."]
    if ctx.graph is not None:
        lines = _graph_impact(ctx.graph, wp.id)
        if lines is not None:
            return [*lines, "- (from .melam/graph.json)"]
    return [*_work_impact(wp, work), "- (from work.toml)"]


def _conflicts(wp: WorkPackage | None, pr: PrInfo, ctx: CardContext) -> list[str]:
    mine = {f.lower() for f in pr.files}
    out: list[str] = []
    for other in ctx.open_prs:
        if other.number == pr.number:
            continue
        hits = sorted(f for f in other.files
                      if f.lower() in mine or (wp is not None and path_in_owns(f, wp.owns)))
        if hits:
            shown = ", ".join(f"`{h}`" for h in hits[:5]) + (" ..." if len(hits) > 5 else "")
            out.append(f"- #{other.number} touches {shown}")
    return out or ["- none"]


def _order_line(wp: WorkPackage | None, ctx: CardContext) -> str:
    if wp is None:
        return "ACR PRs are listed first and land between waves."
    for item in ctx.order:
        if item.id == wp.id:
            return f"{item.position} of {len(ctx.order)}: {item.reason}"
    return "not in the open set"


def build_card(
    wp: WorkPackage | None, pr: PrInfo, work: Work, plan: Mapping[str, Any], ctx: CardContext
) -> str:
    """The card's sections in K4 order. `wp` is None for an ACR PR, which has no WP."""
    outside = [] if wp is None else [f for f in pr.files if not path_in_owns(f, wp.owns)]
    title = f"{wp.id} — {wp.title}" if wp else pr.title
    lines = [f"# {title}", ""]
    meta = f"PR #{pr.number}"
    if wp is not None:
        meta = f"Size {wp.size}, risk {wp.risk}; {meta}"
        if wp.id in plan.get("critical_path", []):
            meta += "; on the critical path"
    lines += [meta, ""]
    if pr.is_acr:
        lines += ["> **RED: ACR: architecture change.** Frozen files change here; it lands "
                  "between waves.", ""]
    if outside:
        lines += [f"> **OUTSIDE OWNS:** {len(outside)} changed file(s) are not in this WP's owns.",
                  ""]

    lines += ["## AC to evidence", "", "| AC | Evidence |", "|---|---|"]
    if wp is not None:
        evidence = parse_evidence(pr.body)
        for n in range(1, len(wp.ac) + 1):
            lines.append(f"| AC{n} | {_cell(evidence.get(n, 'MISSING'))} |")
    else:
        lines.append("| ACR | see the ACR file's why, change and rollback |")

    lines += ["", "## CI", "", *_ci_rows(pr.checks), "", "## Files vs owns", ""]
    for f in pr.files:
        if wp is None:
            lines.append(f"- `{f}`")
        else:
            lines.append(f"- {CROSS if f in outside else TICK} `{f}`")
    if not pr.files:
        lines.append("- no files reported")
    lines += ["", "## Impact", "", *_impact(wp, work, ctx)]
    lines += ["", "## Conflicts", "", *_conflicts(wp, pr, ctx)]
    lines += ["", "## Merge order", "", _order_line(wp, ctx), ""]
    return "\n".join(lines)
