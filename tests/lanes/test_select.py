from __future__ import annotations

from lanes_helpers import plan_dict, work_of, wp

from melam.lanes.select import select_lanes


def test_respects_lanes_max_and_running_count() -> None:
    wps = [wp(f"WP-{n}") for n in (20, 21, 22, 23)]
    work = work_of(*wps)
    plan = plan_dict(["WP-20", "WP-21", "WP-22", "WP-23"])
    assert select_lanes(plan, work, {}, 3) == ["WP-20", "WP-21", "WP-22"]
    # one lane already running: only two slots free
    states = {"WP-23": "running"}
    assert select_lanes(plan, work, states, 3) == ["WP-20", "WP-21"]
    # no free slot
    full = {"WP-22": "running", "WP-23": "running"}
    assert select_lanes(plan, work, full, 2) == []


def test_critical_path_members_come_first() -> None:
    work = work_of(wp("WP-20"), wp("WP-21"), wp("WP-22"))
    plan = plan_dict(["WP-20", "WP-21", "WP-22"], critical=["WP-22", "WP-21"])
    assert select_lanes(plan, work, {}, 2) == ["WP-21", "WP-22"]


def test_skips_owns_overlap_and_non_todo() -> None:
    a = wp("WP-20", owns=("melam/lanes/",))
    b = wp("WP-21", owns=("melam/lanes/brief.py",))  # inside a's prefix: overlaps a
    c = wp("WP-22", owns=("melam/events/",))
    d = wp("WP-23", owns=("docs/",))  # overlaps nothing, but is already in review
    e = wp("WP-24", owns=("melam/events/cli.py",))  # overlaps the running WP-25
    f = wp("WP-25", owns=("melam/events/",))
    work = work_of(a, b, c, d, e, f)
    plan = plan_dict(["WP-20", "WP-21", "WP-22", "WP-23", "WP-24", "WP-25"])
    states = {"WP-23": "review", "WP-25": "running"}
    # WP-25 is running and owns melam/events/, so WP-22 and WP-24 are out too
    assert select_lanes(plan, work, states, 4) == ["WP-20"]


def test_ignores_gates_and_unknown_ids() -> None:
    work = work_of(wp("WP-20"))
    plan = plan_dict(["G1", "WP-20", "WP-99"])
    assert select_lanes(plan, work, {}, 4) == ["WP-20"]
