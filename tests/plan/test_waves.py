from __future__ import annotations

import pytest
from plan_helpers import gate, work, wp

from melam.plan.model import PlanError, Wave
from melam.plan.waves import compute_waves


def shape(waves: list[Wave]) -> list[tuple[int, tuple[str, ...]]]:
    return [(w.index, w.items) for w in waves]


def test_independent_wps_share_wave_one() -> None:
    w = work(wp("WP-02"), wp("WP-01"), wp("WP-03"))
    assert shape(compute_waves(w, set())) == [(1, ("WP-01", "WP-02", "WP-03"))]


def test_gate_adds_layer() -> None:
    w = work(wp("WP-01"), gate("G1", ["WP-01"]), wp("WP-02", ["G1"]))
    assert shape(compute_waves(w, set())) == [(1, ("WP-01",)), (2, ("G1",)), (3, ("WP-02",))]


def test_contract_need_adds_no_layer() -> None:
    w = work(wp("WP-01", ["K1"]), wp("WP-02", ["WP-01", "K2"]))
    assert shape(compute_waves(w, {"K1", "K2"})) == [(1, ("WP-01",)), (2, ("WP-02",))]


def test_wave_is_one_more_than_highest_need() -> None:
    w = work(wp("WP-01"), wp("WP-02", ["WP-01"]), wp("WP-03", ["WP-02"]),
             wp("WP-04", ["WP-01", "WP-03"]))
    assert shape(compute_waves(w, set()))[3] == (4, ("WP-04",))


def test_cycle_raises_plan_error() -> None:
    w = work(wp("WP-01", ["WP-02"]), wp("WP-02", ["WP-01"]), wp("WP-03"))
    with pytest.raises(PlanError, match="WP-01, WP-02"):
        compute_waves(w, set())


def test_unknown_need_raises_plan_error() -> None:
    with pytest.raises(PlanError, match="WP-99"):
        compute_waves(work(wp("WP-01", ["WP-99"])), set())
    with pytest.raises(PlanError, match="K9"):
        compute_waves(work(wp("WP-01", ["K9"])), {"K1"})


def test_duplicate_id_raises_plan_error() -> None:
    with pytest.raises(PlanError, match="WP-01"):
        compute_waves(work(wp("WP-01"), wp("WP-01")), set())


def test_empty_work_has_no_waves() -> None:
    assert compute_waves(work(), set()) == []
