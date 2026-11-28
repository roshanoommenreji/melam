from __future__ import annotations

from collections.abc import Mapping

from plan_helpers import gate, work, wp

from melam.plan.ready import ready_set
from melam.plan.waves import compute_waves

W = work(wp("WP-01"), wp("WP-02"), wp("WP-03", ["WP-01", "K1"]), gate("G1", ["WP-03"]),
         wp("WP-04", ["G1"]))


def ready(states: Mapping[str, str] | None) -> list[str]:
    return ready_set(W, compute_waves(W, {"K1"}), states)


def test_ready_from_fold_and_wave_one_without_log() -> None:
    assert ready(None) == ["WP-01", "WP-02"]
    assert ready({}) == ["WP-01", "WP-02"]
    assert ready({"WP-01": "merged"}) == ["WP-02", "WP-03"]
    assert ready({"WP-01": "done", "WP-02": "running"}) == ["WP-03"]


def test_only_todo_items_are_ready() -> None:
    assert ready({"WP-01": "review", "WP-02": "blocked"}) == []
    assert ready({"WP-01": "dropped"}) == ["WP-02"]  # a dropped need is not done


def test_gate_is_ready_then_passed_unlocks_its_dependants() -> None:
    done = {"WP-01": "merged", "WP-03": "merged"}
    assert ready(done) == ["G1", "WP-02"]
    assert ready({**done, "G1": "passed"}) == ["WP-02", "WP-04"]


def test_unknown_ids_are_ignored_and_unknown_states_count_as_not_done() -> None:
    assert ready({"WP-77": "merged"}) == ["WP-01", "WP-02"]
    assert ready({"WP-01": "weird"}) == ["WP-02"]
