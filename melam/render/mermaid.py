"""Mermaid views: the plan, the architecture, a flow and a neighbourhood of the K7 graph."""

from __future__ import annotations

from collections import deque
from collections.abc import Mapping
from typing import Any, Literal

from melam.blueprint.model import Architecture, Flow

from .text import RenderError, escape_label, escape_message, mermaid_id

__all__ = ["arch_mermaid", "flow_mermaid", "graph_mermaid", "mermaid_id", "plan_mermaid"]

# Shapes by node kind (C03 rule 4): (open, close).
_SHAPES = {
    "actor": ("([", "])"),
    "component": ("[", "]"),
    "store": ("[(", ")]"),
    "guard": ("{{", "}}"),
    "external": ("[[", "]]"),
    "executor": ("[/", "/]"),
}
_ARROWS = {"data": "-->", "control": "-.->", "write": "==>"}
_MESSAGE = {"call": "->>", "return": "-->>", "write": "-)", "self": "->>"}


def _declare(node_id: str, label: str, kind: str) -> str:
    if kind not in _SHAPES:
        raise RenderError(f"unknown node kind '{kind}' on '{node_id}'")
    left, right = _SHAPES[kind]
    return f'{mermaid_id(node_id)}{left}"{escape_label(label)}"{right}'


def arch_mermaid(arch: Architecture, view: Literal["system", "platform"]) -> str:
    """`flowchart LR` from a view's nodes and edges; nodes are declared in (row, col, id) order."""
    if view not in arch.views:
        raise ValueError(f"unknown view '{view}'; use system or platform")
    data = arch.views[view]
    lines = ["flowchart LR"]
    known = {n.id for n in data.nodes}
    for node in sorted(data.nodes, key=lambda n: (n.row, n.col, n.id)):
        lines.append("    " + _declare(node.id, node.label, node.kind))
    for edge in data.edges:
        for end in (edge.source, edge.target):
            if end not in known:
                raise RenderError(f"edge {edge.source} -> {edge.target}: unknown node '{end}'")
        if edge.kind not in _ARROWS:
            raise RenderError(f"unknown edge kind '{edge.kind}'")
        lines.append(
            f'    {mermaid_id(edge.source)} {_ARROWS[edge.kind]}|"{escape_label(edge.label)}"| '
            f"{mermaid_id(edge.target)}"
        )
    return "\n".join(lines) + "\n"


def flow_mermaid(flow: Flow) -> str:
    """`sequenceDiagram` from a `[[devops.flow]]`, in step order."""
    lane_ids = {lane_id for lane_id, _ in flow.lanes}
    lines = ["sequenceDiagram"]
    for lane_id, label in flow.lanes:
        lines.append(f"    participant {mermaid_id(lane_id)} as {escape_message(label)}")
    for step in flow.steps:
        for end in (step.source, step.target):
            if end not in lane_ids:
                raise RenderError(f"flow '{flow.id}': step uses '{end}', which is not a lane id")
        if step.kind not in _MESSAGE:
            raise RenderError(f"flow '{flow.id}': unknown step kind '{step.kind}'")
        lines.append(
            f"    {mermaid_id(step.source)}{_MESSAGE[step.kind]}{mermaid_id(step.target)}: "
            f"{escape_message(step.label)}"
        )
    return "\n".join(lines) + "\n"


def _is_gate(item_id: str) -> bool:
    return item_id.startswith("G") and item_id[1:].isdigit()


def plan_mermaid(
    plan: Mapping[str, Any],
    titles: Mapping[str, str],
    needs: Mapping[str, list[str]],
    *,
    show_contracts: bool = False,
) -> str:
    """`flowchart LR` with one subgraph per wave, `needs` edges and the critical path styled.

    Contract needs are drawn as dotted edges from a `K<n>` node only when `show_contracts` is set.
    """
    lines = ["flowchart LR"]
    items = {i for wave in plan["waves"] for i in wave["items"]}
    for wave in plan["waves"]:
        lines.append(f'    subgraph W{wave["index"]}["Wave {wave["index"]}"]')
        for item in wave["items"]:
            label = f"{item}<br/>{escape_label(titles[item])}" if item in titles else item
            shape = ("{{", "}}") if _is_gate(item) else ("[", "]")
            lines.append(f'        {mermaid_id(item)}{shape[0]}"{label}"{shape[1]}')
        lines.append("    end")
    contracts: set[str] = set()
    for item in sorted(items):
        for need in sorted(needs.get(item, [])):
            if need in items:
                lines.append(f"    {mermaid_id(need)} --> {mermaid_id(item)}")
            elif show_contracts:
                contracts.add(need)
                lines.append(f"    {mermaid_id(need)} -.-> {mermaid_id(item)}")
    for contract in sorted(contracts):
        lines.append(f'    {mermaid_id(contract)}["{escape_label(contract)}"]')
    critical = plan["critical_path"]
    gates = sorted(i for i in items if _is_gate(i))
    lines.append("    classDef critical stroke-width:3px")
    lines.append("    classDef gate stroke-dasharray:4 2")
    if critical:
        lines.append(f"    class {','.join(mermaid_id(i) for i in critical)} critical")
    if gates:
        lines.append(f"    class {','.join(mermaid_id(i) for i in gates)} gate")
    return "\n".join(lines) + "\n"


def graph_mermaid(
    graph: Mapping[str, Any],
    *,
    root: str | None = None,
    depth: int = 2,
    include_paths: bool = False,
    limit: int = 60,
) -> str:
    """A neighbourhood of the K7 graph: breadth first from `root` to `depth` over edges in both
    directions, at most `limit` nodes (cut after sorting by distance, then id)."""
    nodes = {
        n["id"]: n for n in graph["nodes"] if include_paths or n.get("type") != "path"
    }
    edges = [e for e in graph["edges"] if e["from"] in nodes and e["to"] in nodes]
    if root is None:
        dist = dict.fromkeys(nodes, 0)
    else:
        if root not in nodes:
            raise RenderError(f"no node '{root}' in the graph")
        around: dict[str, set[str]] = {i: set() for i in nodes}
        for e in edges:
            around[e["from"]].add(e["to"])
            around[e["to"]].add(e["from"])
        dist = {root: 0}
        queue = deque([root])
        while queue:
            current = queue.popleft()
            if dist[current] == depth:
                continue
            for other in sorted(around[current]):
                if other not in dist:
                    dist[other] = dist[current] + 1
                    queue.append(other)
    ordered = sorted(dist, key=lambda i: (dist[i], i))
    kept = ordered[:limit]
    keep = set(kept)
    lines = ["flowchart LR"]
    for node_id in sorted(kept):
        label = str(nodes[node_id].get("label") or "")
        head = escape_label(node_id)
        body = f"{head}<br/>{escape_label(label)}" if label and label != node_id else head
        lines.append(f'    {mermaid_id(node_id)}["{body}"]')
    for e in sorted(edges, key=lambda e: (e["from"], e["to"], e["type"])):
        if e["from"] in keep and e["to"] in keep:
            text = escape_label(str(e.get("label") or e["type"]))
            lines.append(f'    {mermaid_id(e["from"])} -->|"{text}"| {mermaid_id(e["to"])}')
    if len(ordered) > len(kept):
        lines.append("    %% truncated")
    return "\n".join(lines) + "\n"

