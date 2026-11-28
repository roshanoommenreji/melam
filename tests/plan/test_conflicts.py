from __future__ import annotations

from plan_helpers import work, wp

from melam.blueprint.model import Work
from melam.plan.conflicts import find_conflicts
from melam.plan.waves import compute_waves


def conflicts(w: Work) -> list[tuple[int, str, str, str]]:
    return [(c.wave, c.a, c.b, c.path) for c in find_conflicts(w, compute_waves(w, set()))]


def test_same_wave_prefix_overlap_reported_with_shorter_path() -> None:
    w = work(wp("WP-03", owns=["blueprint/components/C01.md", "x/"]),
             wp("WP-04", owns=["blueprint/", "y/"]))
    assert conflicts(w) == [(1, "WP-03", "WP-04", "blueprint/")]


def test_case_insensitive_and_different_waves_ignored() -> None:
    w = work(wp("WP-01", owns=["Melam/Plan/"]), wp("WP-02", owns=["melam/plan/cli.py"]),
             wp("WP-03", ["WP-01"], owns=["melam/plan/"]))
    assert conflicts(w) == [(1, "WP-01", "WP-02", "Melam/Plan/")]


def test_one_record_per_pair_with_smallest_path() -> None:
    w = work(wp("WP-01", owns=["b/", "a/"]), wp("WP-02", owns=["a/", "b/"]))
    assert conflicts(w) == [(1, "WP-01", "WP-02", "a/")]


def test_file_and_longer_file_name_do_not_conflict() -> None:
    w = work(wp("WP-01", owns=["melam/cli.py"]), wp("WP-02", owns=["melam/cli.pyx"]))
    assert conflicts(w) == []
