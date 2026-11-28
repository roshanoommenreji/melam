from __future__ import annotations

from lanes_helpers import wp

from melam.lanes.model import OrderedPr
from melam.lanes.order import merge_order


def ids(order: list[OrderedPr]) -> list[str]:
    return [o.id for o in order]


def test_dependency_then_lower_risk_then_smaller() -> None:
    x = wp("WP-30", size="M", risk="low")
    y = wp("WP-31", size="S", risk="high")
    z = wp("WP-32", size="S", risk="low", needs=("WP-30",))
    order = merge_order([z, y, x], set())
    # WP-32 waits for WP-30 (open too); after that low risk beats high risk
    assert ids(order) == ["WP-30", "WP-32", "WP-31"]
    assert [o.position for o in order] == [1, 2, 3]
    assert all(o.reason for o in order)

    # a high-risk need still lands before its dependant, whatever the dependant's risk
    t = wp("WP-33", risk="high")
    r = wp("WP-34", risk="low", needs=("WP-33",))
    assert ids(merge_order([r, t], set())) == ["WP-33", "WP-34"]

    # equal risk: smaller first; equal size: lower id
    big = wp("WP-35", size="L")
    small = wp("WP-36", size="S")
    mid_a, mid_b = wp("WP-38", size="M"), wp("WP-37", size="M")
    assert ids(merge_order([big, small], set())) == ["WP-36", "WP-35"]
    assert ids(merge_order([mid_a, mid_b], set())) == ["WP-37", "WP-38"]


def test_reason_names_the_rule_that_decided() -> None:
    low, high = wp("WP-30", risk="low"), wp("WP-31", risk="high")
    assert "risk" in merge_order([high, low], set())[0].reason
    small, big = wp("WP-32", size="S"), wp("WP-33", size="L")
    assert "size" in merge_order([big, small], set())[0].reason
    a, b = wp("WP-34"), wp("WP-35")
    assert "id" in merge_order([b, a], set())[0].reason
    dep = merge_order([wp("WP-37", needs=("WP-36",)), wp("WP-36")], set())
    assert "WP-36" in dep[1].reason


def test_done_needs_do_not_hold_a_pr_back() -> None:
    a = wp("WP-30", needs=("WP-10",))
    assert ids(merge_order([a], {"WP-10"})) == ["WP-30"]
    assert merge_order([], set()) == []


def test_a_cycle_does_not_loop_forever() -> None:
    a = wp("WP-30", needs=("WP-31",))
    b = wp("WP-31", needs=("WP-30",))
    assert ids(merge_order([b, a], set())) == ["WP-30", "WP-31"]
