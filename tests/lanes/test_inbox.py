from __future__ import annotations

from lanes_helpers import ev, gate, plan_dict, pr, work_of, wp

from melam.events import fold
from melam.lanes.inbox import build_inbox, format_inbox


def world():  # type: ignore[no-untyped-def]
    a = wp("WP-40", risk="low", size="S")
    b = wp("WP-41", risk="high", size="S")
    c = wp("WP-42")
    d = wp("WP-43")
    e = wp("WP-44", needs=("WP-45",))
    done = wp("WP-45")
    work = work_of(a, b, c, d, e, done, gates=(gate("G2", needs=("WP-45",)),
                                                gate("G3", needs=("WP-44",))))
    events = [
        ev("WP-45", "merged", by="roshan"),
        ev("WP-41", "pr_opened", by="lane:wp-41", ref="#8"),
        ev("WP-40", "pr_opened", by="lane:wp-40", ref="#7"),
        ev("WP-42", "blocked", by="lane:wp-42", note="needs-input: A or B?"),
        ev("WP-43", "started", by="lane:wp-43"),
        ev("ACR-003", "acr_opened", by="coordinator", ref="ACR-003"),
        ev("ACR-002", "acr_opened"),
        ev("ACR-002", "acr_merged", by="roshan"),
    ]
    return work, fold(events)


def test_order_acr_gate_pr_question() -> None:
    work, folded = world()
    plan = plan_dict(["G2", "WP-44"])
    items = build_inbox(work, plan, folded, None)
    assert [(i.kind, i.id) for i in items] == [
        ("acr", "ACR-003"),
        ("gate", "G2"),
        ("pr", "WP-40"),   # low risk lands before high risk
        ("pr", "WP-41"),
        ("question", "WP-42"),
    ]
    by_id = {i.id: i for i in items}
    assert by_id["WP-40"].ref == "#7" and "risk" in by_id["WP-40"].detail
    assert by_id["WP-42"].detail == "needs-input: A or B?"
    assert by_id["ACR-003"].red is True


def test_gh_prs_add_acr_prs_and_dedupe_with_events() -> None:
    work, folded = world()
    prs = [
        pr(30, "acr/ACR-003-fix", title="ACR-003: fix K4"),   # also open in events
        pr(31, "acr/ACR-009-new", title="ACR-009: new rule"),  # only on GitHub
        pr(7, "wp/WP-40-x", title="WP-40 work", checks={"lint": "success", "types": "failure"}),
    ]
    items = build_inbox(work, plan_dict([]), folded, prs)
    acr = [i for i in items if i.kind == "acr"]
    assert [i.id for i in acr] == ["ACR-003", "ACR-009"]
    assert acr[0].ref == "#30" and acr[1].ref == "#31"
    wp40 = next(i for i in items if i.id == "WP-40")
    assert "types fail" in wp40.detail or "1 check failing" in wp40.detail


def test_empty_inbox_and_text_format() -> None:
    work = work_of(wp("WP-40"))
    assert build_inbox(work, plan_dict([]), {}, None) == []
    assert format_inbox([], "") == "nothing is waiting on Roshan"

    work2, folded = world()
    items = build_inbox(work2, plan_dict(["G2"]), folded, None)
    text = format_inbox(items, "gh not available; listed from events only")
    lines = text.splitlines()
    assert lines[0] == "gh not available; listed from events only"
    assert any(line.startswith("1. RED ACR-003") for line in lines)
    assert any(line.startswith("2. gate G2") for line in lines)
    assert any("WP-42" in line and "question" in line for line in lines)
