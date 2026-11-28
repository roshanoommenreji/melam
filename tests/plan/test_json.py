from __future__ import annotations

import json

from plan_helpers import gate, work, wp

from melam.plan.plan import compute_plan, to_json

W = work(
    wp("WP-01", owns=["a/"]), wp("WP-02", owns=["a/b.py"]),
    wp("WP-03", ["WP-01", "K1"], size="L"), gate("G1", ["WP-03"]),
)


def test_output_is_byte_identical_and_has_k2_keys() -> None:
    a = to_json(compute_plan(W, {"K1"}, lanes_max=3))
    b = to_json(compute_plan(W, {"K1"}, lanes_max=3))
    assert a == b and a.endswith("}\n") and not a.endswith("\n\n")
    data = json.loads(a)
    assert set(data) == {"version", "waves", "critical_path", "width", "conflicts", "ready", "eta"}
    assert data["version"] == 1
    assert set(data["eta"]) == {"lanes_max", "hours_per_size", "wave_hours", "total_hours"}
    assert data["waves"][0] == {"index": 1, "items": ["WP-01", "WP-02"]}
    assert data["conflicts"] == [{"wave": 1, "a": "WP-01", "b": "WP-02", "path": "a/"}]
    assert data["critical_path"] == ["WP-01", "WP-03", "G1"]
    assert data["width"] == 2
    assert data["ready"] == ["WP-01", "WP-02"]
    assert a == json.dumps(data, indent=2, sort_keys=True) + "\n"
    assert "\r" not in a


def test_states_change_ready_but_not_the_rest() -> None:
    base = json.loads(to_json(compute_plan(W, {"K1"})))
    later = json.loads(to_json(compute_plan(W, {"K1"}, states={"WP-01": "merged"})))
    assert later["ready"] == ["WP-02", "WP-03"]
    assert {k: v for k, v in later.items() if k != "ready"} == {
        k: v for k, v in base.items() if k != "ready"
    }


def test_width_counts_wps_not_gates() -> None:
    plan = compute_plan(work(wp("WP-01"), gate("G1", ["WP-01"]), gate("G2", ["WP-01"])), set())
    assert plan.width == 1
    assert compute_plan(work(), set()).width == 0
