from __future__ import annotations

import json

from melam.retro.metrics import Metric
from melam.retro.render import render_json, render_text

MS = [
    Metric("prs_per_wp", 1.5, "PRs", 1.2, "max", 2, False, "gh unavailable"),
    Metric("lanes_busy", None, "lanes", 2.0, "min", 0, None, "needs a merge"),
    Metric("hand_edits_to_generated", 0.0, "files", 0.0, "max", 1, True, ""),
]


def test_json_is_sorted_and_stable() -> None:
    a = render_json(MS, skipped=3)
    assert a == render_json(list(MS), skipped=3)
    obj = json.loads(a)
    assert obj["version"] == 1 and obj["skipped_event_lines"] == 3
    assert [m["id"] for m in obj["metrics"]] == [m.id for m in MS]  # fixed order, not sorted
    assert obj["metrics"][1]["value"] is None and obj["metrics"][1]["passed"] is None
    assert list(obj) == sorted(obj) and list(obj["metrics"][0]) == sorted(obj["metrics"][0])
    assert a.startswith('{\n  "metrics"')


def test_text_has_header_table_and_failed_lines() -> None:
    text = render_text(MS, date="2026-11-28", project="Melam", baseline="ARCH-1.1", skipped=2)
    lines = text.splitlines()
    assert "2026-11-28" in lines[0] and "Melam" in text and "ARCH-1.1" in text
    assert "skipped 2 malformed event line(s)" in text
    assert "| n/a |" in text or "n/a" in text
    assert lines[-1].startswith("- prs_per_wp") and "1.5" in lines[-1]
    assert sum(ln.startswith("- ") for ln in lines) == 1  # only the failed target


def test_text_with_all_targets_met() -> None:
    text = render_text([MS[2]], date="2026-11-28", project="P", baseline="none")
    assert text.rstrip().endswith("All measured targets met.")
    assert render_text(MS, date="d", project="P", baseline="b") == render_text(
        list(MS), date="d", project="P", baseline="b"
    )
