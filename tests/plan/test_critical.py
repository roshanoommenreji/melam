from __future__ import annotations

from plan_helpers import gate, work, wp

from melam.blueprint.model import Work
from melam.plan.critical import critical_path
from melam.plan.waves import compute_waves


def path(w: Work) -> list[str]:
    return critical_path(w, compute_waves(w, set()))


def test_weights_s1_m2_l3_gate0() -> None:
    # Branch A is two S (2); branch B is one L (3), so B wins.
    w = work(wp("WP-01"), wp("WP-02", ["WP-01"]), wp("WP-03", size="L"),
             wp("WP-04", ["WP-02", "WP-03"], size="S"))
    assert path(w) == ["WP-03", "WP-04"]
    # An M (2) beats an S.
    w = work(wp("WP-01", size="M"), wp("WP-02", size="S"), wp("WP-05", ["WP-01", "WP-02"]))
    assert path(w) == ["WP-01", "WP-05"]


def test_tie_goes_to_lower_id_and_gate_ends_path() -> None:
    w = work(wp("WP-02"), wp("WP-01"), wp("WP-03", ["WP-01", "WP-02"]),
             gate("G1", ["WP-03"]))
    # WP-01 and WP-02 tie, so WP-01; G1 weighs 0, ties WP-03 and has the lower id.
    assert path(w) == ["WP-01", "WP-03", "G1"]


def test_single_item() -> None:
    assert path(work(wp("WP-01"))) == ["WP-01"]


def test_empty_work_has_empty_path() -> None:
    assert critical_path(work(), []) == []
