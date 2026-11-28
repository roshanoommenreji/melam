from __future__ import annotations

from plan_helpers import gate, work, wp

from melam.plan.eta import DEFAULT_HOURS, estimate
from melam.plan.waves import compute_waves


def test_wave_hours_ceil_divided_by_min_lanes_and_items() -> None:
    w = work(
        wp("WP-01", size="L"), wp("WP-02", size="M"), wp("WP-03", size="S"),  # 6 + 3 + 1 = 10
        gate("G1", ["WP-01", "WP-02", "WP-03"]),
        wp("WP-04", ["G1"], size="M"),  # 3, one item
    )
    waves = compute_waves(w, set())
    eta = estimate(w, waves, 4, DEFAULT_HOURS)
    assert eta.wave_hours == (4, 0, 3)  # ceil(10 / min(4, 3)); a gate-only wave costs 0
    assert eta.total_hours == 7
    assert estimate(w, waves, 2, DEFAULT_HOURS).wave_hours == (5, 0, 3)  # ceil(10 / 2)
    assert estimate(w, waves, 1, DEFAULT_HOURS).wave_hours[0] == 10


def test_custom_hours_replace_the_default() -> None:
    w = work(wp("WP-01"), wp("WP-02"))
    eta = estimate(w, compute_waves(w, set()), 4, {"S": 5, "M": 6, "L": 7})
    assert eta.wave_hours == (5,)
    assert eta.hours_per_size == {"S": 5, "M": 6, "L": 7}
