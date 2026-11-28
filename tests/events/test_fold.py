from __future__ import annotations

from events_helpers import ev

from melam.events import fold, state_map


def test_last_state_setting_event_wins_and_ready_is_ignored() -> None:
    f = fold(
        [
            ev("WP-07", "started", ts="2026-11-28T10:00:00+05:30", by="lane:wp-07"),
            ev("WP-07", "pr_opened", ref="#12", ts="2026-11-28T11:00:00+05:30", note="14 tests"),
            ev("WP-07", "blocked", ts="2026-11-28T11:30:00+05:30", note="why"),
            ev("WP-07", "unblocked", ts="2026-11-28T11:40:00+05:30"),
            ev("WP-07", "ready", ts="2026-11-28T12:00:00+05:30"),
        ]
    )
    s = f["WP-07"]
    assert (s.state, s.since, s.pr) == ("running", "2026-11-28T11:40:00+05:30", "#12")
    assert state_map(f) == {"WP-07": "running"}


def test_fold_follows_append_order_not_ts() -> None:
    f = fold(
        [
            ev("WP-07", "merged", ts="2026-11-28T12:00:00+05:30"),
            ev("WP-07", "pr_opened", ref="#2", ts="2026-11-28T09:00:00+05:30"),  # skewed clock
        ]
    )
    assert f["WP-07"].state == "review"


def test_ready_alone_sets_no_state() -> None:
    f = fold([ev("WP-07", "ready")])
    assert "WP-07" not in f
    assert state_map(f, ["WP-07"]) == {"WP-07": "todo"}


def test_gate_and_acr_states() -> None:
    f = fold(
        [
            ev("G1", "gate_passed", by="roshan", ref="#1"),
            ev("ACR-001", "acr_opened", ref="#2"),
            ev("ACR-002", "acr_opened"),
            ev("ACR-002", "acr_closed"),
            ev("ACR-001", "acr_merged", by="roshan"),
            ev("WP-01", "dropped"),
            ev("WP-02", "done"),
            ev("WP-03", "merged", by="roshan", ref="#4"),
        ]
    )
    assert state_map(f) == {
        "G1": "passed",
        "ACR-001": "approved",
        "ACR-002": "rejected",
        "WP-01": "dropped",
        "WP-02": "done",
        "WP-03": "merged",
    }
    assert f["ACR-001"].by == "roshan"


def test_no_events_is_todo() -> None:
    assert state_map(fold([]), ["WP-01", "G1"]) == {"WP-01": "todo", "G1": "todo"}
    f = fold([ev("WP-01", "started")])
    assert state_map(f, ["WP-01", "WP-02"]) == {"WP-01": "running", "WP-02": "todo"}


def test_done_does_not_unlock_before_merged() -> None:
    """K4: a lane's `done` records nothing until Roshan has merged its PR."""
    waiting = [
        ev("WP-13", "started", by="lane:wp-13"),
        ev("WP-13", "pr_opened", by="coordinator", ref="#9"),
        ev("WP-13", "done", by="lane:wp-13"),
    ]
    assert state_map(fold(waiting))["WP-13"] == "review"  # still not done
    merged = [*waiting, ev("WP-13", "merged", by="roshan", ref="#9"), waiting[2]]
    assert state_map(fold(merged))["WP-13"] == "done"
    # the coordinator can close a WP that never had a PR (Inception), as in the real log
    assert state_map(fold([ev("WP-01", "done", by="lane:l1")]))["WP-01"] == "done"
    assert state_map(fold([waiting[1], ev("WP-13", "done", by="coordinator")]))["WP-13"] == "done"
