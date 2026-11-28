from __future__ import annotations

from pathlib import Path

import pytest
from render_helpers import NEEDS, TITLES, sample_plan

from melam.blueprint.arch import load_architecture
from melam.blueprint.model import (
    Architecture,
    Edge,
    Flow,
    Node,
    Step,
    View,
)
from melam.render.mermaid import arch_mermaid, flow_mermaid, mermaid_id, plan_mermaid
from melam.render.text import RenderError


def arch(nodes: list[Node], edges: list[Edge] | None = None) -> Architecture:
    return Architecture(
        project="t", baseline="ARCH-1.0",
        views={"system": View(tuple(nodes), tuple(edges or ())), "platform": View()},
        flows=(), environments=(),
    )


def node(nid: str, kind: str, label: str = "L", row: float = 0, col: float = 0) -> Node:
    return Node(id=nid, label=label, kind=kind, definition="d", row=row, col=col)


def test_ids_sanitised_and_labels_quoted() -> None:
    assert mermaid_id("WP-07") == "WP_07"
    assert mermaid_id("sys:c01-blueprint") == "sys_c01_blueprint"
    assert mermaid_id("end") == "n_end"
    text = arch_mermaid(arch([node("a-b", "component", 'say "hi" <b>')]), "system")
    assert 'a_b["say #quot;hi#quot; #lt;b#gt;"]' in text
    long = arch_mermaid(arch([node("a", "component", "word " * 20)]), "system")
    assert "<br/>" in long


def test_edge_kind_arrows_and_node_shapes() -> None:
    shapes = ["actor", "component", "store", "guard", "external", "executor"]
    nodes = [node(k, k, k.upper()) for k in shapes]
    edges = [Edge("actor", "component", "d", "data"), Edge("actor", "store", "c", "control"),
             Edge("store", "guard", "w", "write")]
    text = arch_mermaid(arch(nodes, edges), "system")
    assert 'actor(["ACTOR"])' in text
    assert 'component["COMPONENT"]' in text
    assert 'store[("STORE")]' in text
    assert 'guard{{"GUARD"}}' in text
    assert 'external[["EXTERNAL"]]' in text
    assert 'executor[/"EXECUTOR"/]' in text
    assert 'actor -->|"d"| component' in text
    assert 'actor -.->|"c"| store' in text
    assert 'store ==>|"w"| guard' in text


def test_nodes_declared_in_row_col_id_order() -> None:
    nodes = [node("z", "actor", row=0, col=1), node("a", "actor", row=1, col=0),
             node("m", "actor", row=0, col=0)]
    lines = arch_mermaid(arch(nodes), "system").splitlines()
    assert [ln.strip().split("(")[0] for ln in lines[1:]] == ["m", "z", "a"]


def test_unknown_kind_dangling_edge_and_bad_view() -> None:
    with pytest.raises(RenderError, match="kind"):
        arch_mermaid(arch([node("a", "wizard")]), "system")
    with pytest.raises(RenderError, match="zzz"):
        arch_mermaid(arch([node("a", "actor")], [Edge("a", "zzz", "x", "data")]), "system")
    with pytest.raises(ValueError, match="view"):
        arch_mermaid(arch([]), "other")  # type: ignore[arg-type]


def test_empty_view_is_valid() -> None:
    assert arch_mermaid(arch([]), "platform") == "flowchart LR\n"


def test_plan_view_marks_critical_path() -> None:
    text = plan_mermaid(sample_plan(), TITLES, NEEDS)
    assert text.startswith("flowchart LR\n")
    assert 'subgraph W1["Wave 1"]' in text and 'subgraph W3["Wave 3"]' in text
    assert 'WP_01["WP-01<br/>First"]' in text
    assert "WP_01 --> WP_02" in text and "WP_02 --> G1" in text
    assert "K1" not in text
    assert "class WP_01,WP_02,G1 critical" in text
    assert "class G1 gate" in text
    assert "classDef critical" in text and "classDef gate" in text
    with_k = plan_mermaid(sample_plan(), TITLES, NEEDS, show_contracts=True)
    assert 'K1["K1"]' in with_k and "K1 -.-> WP_02" in with_k


def test_flow_view_is_sequence_diagram_in_step_order() -> None:
    flow = Flow(
        id="f", title="T", trigger="t", outcome="o",
        lanes=(("lane", "Lane"), ("github", "GitHub CI")),
        steps=(
            Step("lane", "github", "call", "push #1; PR"),
            Step("github", "github", "self", "checks"),
            Step("github", "lane", "return", "ok"),
            Step("lane", "github", "write", "merge"),
        ),
    )
    lines = flow_mermaid(flow).splitlines()
    assert lines[0] == "sequenceDiagram"
    assert "    participant lane as Lane" in lines
    body = [ln.strip() for ln in lines if "participant" not in ln][1:]
    assert body == [
        "lane->>github: push #35;1#59; PR",
        "github->>github: checks",
        "github-->>lane: ok",
        "lane-)github: merge",
    ]


def test_flow_with_unknown_lane_is_refused() -> None:
    flow = Flow("f", "T", "t", "o", (("a", "A"),), (Step("a", "b", "call", "x"),))
    with pytest.raises(RenderError, match="b"):
        flow_mermaid(flow)


def test_real_architecture_toml_renders_both_views(repo_root: Path) -> None:
    real = load_architecture(repo_root / "blueprint" / "architecture" / "architecture.toml")
    for view in ("system", "platform"):
        text = arch_mermaid(real, view)  # type: ignore[arg-type]
        assert text.startswith("flowchart LR\n") and len(text.splitlines()) > 5
    assert all(flow_mermaid(f).startswith("sequenceDiagram") for f in real.flows)
