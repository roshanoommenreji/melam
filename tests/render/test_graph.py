from __future__ import annotations

from typing import Any

import pytest

from melam.render.mermaid import graph_mermaid
from melam.render.text import RenderError


def g(nodes: list[tuple[str, str]], edges: list[tuple[str, str, str]]) -> dict[str, Any]:
    return {
        "version": 1,
        "nodes": [{"id": i, "type": t, "label": f"label {i}"} for i, t in nodes],
        "edges": [{"from": a, "to": b, "type": t} for a, b, t in edges],
    }


CHAIN = g(
    [("A", "wp"), ("B", "wp"), ("C", "wp"), ("D", "wp"), ("file:x/", "path")],
    [("A", "B", "needs"), ("B", "C", "needs"), ("C", "D", "needs"), ("A", "file:x/", "owns")],
)


def test_neighbourhood_depth_limit_and_truncation_comment() -> None:
    near = graph_mermaid(CHAIN, root="A", depth=1)
    assert 'A["A<br/>label A"]' in near and 'B["B<br/>label B"]' in near
    assert "C[" not in near and "%% truncated" not in near
    assert 'A -->|"needs"| B' in near
    both_ways = graph_mermaid(CHAIN, root="C", depth=1)  # follows edges in both directions
    assert "B[" in both_ways and "D[" in both_ways and "A[" not in both_ways
    cut = graph_mermaid(CHAIN, root="A", depth=3, limit=2)
    assert cut.count("<br/>") == 2 and "%% truncated" in cut
    assert 'A -->|"needs"| B' in cut


def test_path_nodes_hidden_unless_requested() -> None:
    hidden = graph_mermaid(CHAIN, root="A", depth=1)
    assert "file_x" not in hidden
    shown = graph_mermaid(CHAIN, root="A", depth=1, include_paths=True)
    assert "file_x_" in shown and 'A -->|"owns"| file_x_' in shown


def test_flows_to_edges_keep_their_label() -> None:
    graph = g([("sys:a", "component"), ("sys:b", "component")], [("sys:a", "sys:b", "flows_to")])
    graph["edges"][0]["label"] = "reads"
    assert 'sys_a -->|"reads"| sys_b' in graph_mermaid(graph)


def test_no_root_draws_everything_up_to_limit_and_missing_root_is_refused() -> None:
    assert graph_mermaid(CHAIN).count("<br/>") == 4  # the path node is skipped
    with pytest.raises(RenderError, match="nope"):
        graph_mermaid(CHAIN, root="nope")


def test_empty_graph_is_valid() -> None:
    assert graph_mermaid({"nodes": [], "edges": []}) == "flowchart LR\n"
