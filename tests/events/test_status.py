from __future__ import annotations

import json

from events_helpers import ev

from melam.events import fold, format_status

EVENTS = [
    ev("WP-02", "started", by="lane:wp-02"),
    ev("WP-02", "pr_opened", ref="#5", note="3 tests"),
    ev("G1", "gate_passed", by="roshan", ref="#1"),
    ev("ACR-001", "acr_opened", ref="#2"),
]


def test_json_is_sorted_and_stable() -> None:
    f = fold(EVENTS)
    a = format_status(f, ["WP-10", "WP-02", "G1", "ACR-001"], 2, True)
    b = format_status(fold(list(EVENTS)), ["ACR-001", "G1", "WP-02", "WP-10"], 2, True)
    assert a == b
    obj = json.loads(a)
    assert obj["version"] == 1 and obj["skipped"] == 2
    assert [i["id"] for i in obj["items"]] == ["ACR-001", "G1", "WP-02", "WP-10"]
    assert obj["items"][3]["state"] == "todo"
    assert list(obj) == sorted(obj) and a.startswith('{\n  "items"')


def test_text_rows_sorted_with_skipped_line() -> None:
    text = format_status(fold(EVENTS), ["WP-02", "G10", "G2", "WP-10"], 3, False)
    lines = text.splitlines()
    assert lines[0].split() == ["ID", "STATE", "SINCE", "REF", "NOTE"]
    assert [ln.split()[0] for ln in lines[1:-1]] == ["ACR-001", "G1", "G2", "G10", "WP-02", "WP-10"]
    wp02 = next(ln for ln in lines if ln.startswith("WP-02"))
    assert "review" in wp02 and "#5" in wp02 and "3 tests" in wp02
    assert lines[-1] == "skipped 3 malformed line(s)"


def test_no_skipped_line_when_zero() -> None:
    assert "skipped" not in format_status(fold(EVENTS), [], 0, False)
