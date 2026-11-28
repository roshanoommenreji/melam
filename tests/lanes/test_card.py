from __future__ import annotations

from lanes_helpers import pr, work_of, wp

from melam.lanes.card import build_card
from melam.lanes.model import CardContext, OrderedPr
from melam.lanes.order import merge_order

BODY = """## Goal
Do it.

## Evidence
- [x] AC1: tests/lanes/test_card.py::test_x passes
- [x] **AC2**: `uv run pytest -q` prints 12 passed

## Checks
all green
"""

CHECKS = {"lint": "success", "types": "failure", "tests": "success", "gitleaks": "success"}


def card(files: tuple[str, ...], body: str = BODY, branch: str = "wp/WP-14-lanes",
         checks: dict[str, str] | None = None, ctx: CardContext | None = None) -> str:
    w = wp("WP-14", title="Lanes", size="L", risk="high", component="C05",
           owns=("melam/lanes/", "tests/lanes/"))
    other = wp("WP-15", needs=("WP-14",))
    this = pr(14, branch, files=files, body=body, checks=CHECKS if checks is None else checks)
    return build_card(w, this, work_of(w, other), {"ready": []},
                      ctx or CardContext(open_prs=(this,)))


def test_files_outside_owns_flagged() -> None:
    inside = card(("melam/lanes/brief.py", "Tests/Lanes/test_x.py"))
    assert "✓ `melam/lanes/brief.py`" in inside
    assert "✓ `Tests/Lanes/test_x.py`" in inside  # compared without case
    assert "OUTSIDE OWNS" not in inside

    bad = card(("melam/lanes/brief.py", "melam/cli.py"))
    assert "✗ `melam/cli.py`" in bad
    assert bad.index("OUTSIDE OWNS") < bad.index("## ")  # on the header, before any section


def test_missing_ac_evidence_and_acr_red_banner() -> None:
    text = card(("melam/lanes/a.py",))
    assert "| AC1 | tests/lanes/test_card.py::test_x passes |" in text
    assert "| AC2 | `uv run pytest -q` prints 12 passed |" in text
    # a WP with a third AC that the PR never mentions
    w = wp("WP-14", ac=("one", "two", "three"), owns=("melam/lanes/",))
    this = pr(14, "wp/WP-14-x", body=BODY, files=("melam/lanes/a.py",))
    three = build_card(w, this, work_of(w), {}, CardContext(open_prs=(this,)))
    assert "| AC3 | MISSING |" in three
    # no Evidence section at all: every AC is MISSING and the card still builds
    none = card(("melam/lanes/a.py",), body="just words")
    assert "| AC1 | MISSING |" in none and "| AC2 | MISSING |" in none

    assert "ACR: architecture change" not in text
    acr = card(("blueprint/contracts/K4-lane-brief.md",), branch="acr/ACR-004-fix")
    assert "ACR: architecture change" in acr
    assert acr.splitlines()[0].startswith("# ")  # still a card with a header


def test_ci_table_has_one_row_per_required_check() -> None:
    text = card(("melam/lanes/a.py",))
    assert "| lint | pass |" in text
    assert "| types | fail |" in text
    assert "| arch-verify | not reported |" in text
    assert text.count("| not reported |") == 1


def test_impact_conflicts_and_order() -> None:
    w = wp("WP-14", owns=("melam/lanes/",), size="L", risk="high", component="C05")
    this = pr(14, "wp/WP-14-x", files=("melam/lanes/a.py",), body=BODY)
    rival = pr(15, "wp/WP-15-y", files=("melam/lanes/a.py", "docs/x.md"))
    inside = pr(16, "wp/WP-16-z", files=("melam/lanes/deep/b.py",))
    clear = pr(17, "wp/WP-17-q", files=("docs/y.md",))
    dependant = wp("WP-18", needs=("WP-14",))
    order = tuple(merge_order([w], set()))
    ctx = CardContext(open_prs=(this, rival, inside, clear), order=order)
    text = build_card(w, this, work_of(w, dependant), {}, ctx)
    assert "from work.toml" in text and "WP-18" in text and "C05" in text
    assert "#15" in text and "#16" in text and "#17" not in text
    assert "1 of 1" in text


def test_impact_from_graph_when_present() -> None:
    w = wp("WP-14", owns=("melam/lanes/",))
    this = pr(14, "wp/WP-14-x", files=("melam/lanes/a.py",), body=BODY)
    graph = {"nodes": [{"id": "WP-14", "type": "wp"}, {"id": "WP-20", "type": "wp"},
                       {"id": "WP-21", "type": "wp"}, {"id": "C05", "type": "component"},
                       {"id": "K4", "type": "contract"}],
             "edges": [{"from": "WP-20", "to": "WP-14", "type": "needs"},
                       {"from": "WP-21", "to": "WP-20", "type": "needs"},
                       {"from": "WP-14", "to": "K4", "type": "uses"},
                       {"from": "WP-14", "to": "C05", "type": "implemented_by"}]}
    ctx = CardContext(open_prs=(this,), graph=graph)
    text = build_card(w, this, work_of(w), {}, ctx)
    assert "from .melam/graph.json" in text
    assert "WP-20" in text and "WP-21" in text and "K4" in text and "C05" in text
    broken = CardContext(open_prs=(this,), graph={"nodes": "nope"})
    assert "from work.toml" in build_card(w, this, work_of(w), {}, broken)


def test_acr_card_without_a_wp() -> None:
    this = pr(9, "acr/ACR-004-fix", files=("blueprint/contracts/K4-lane-brief.md",), body="x")
    text = build_card(None, this, work_of(), {}, CardContext(open_prs=(this,)))
    assert "ACR: architecture change" in text
    assert "✗" not in text and "OUTSIDE OWNS" not in text
    assert OrderedPr  # exported for the card context
