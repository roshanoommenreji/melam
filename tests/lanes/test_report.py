from __future__ import annotations

import pytest
from lanes_helpers import ev

from melam.events import validate_event
from melam.lanes.model import ReportError
from melam.lanes.report import parse_report, report_to_event

DASH = "—"


def test_parses_first_line_and_extras() -> None:
    msg = (
        f"WP-07: pr-open {DASH} Jira push, 14 tests\n"
        "pr: #12\ntests: 14 passed\nacr: ACR-003\nquestion: which space?\nstray line\n"
    )
    r = parse_report(msg)
    assert (r.wp_id, r.status, r.summary) == ("WP-07", "pr-open", "Jira push, 14 tests")
    assert r.extras == {"pr": "#12", "tests": "14 passed", "acr": "ACR-003",
                        "question": "which space?"}
    # a hyphen or a double hyphen is accepted for the dash; only the first line is parsed
    assert parse_report("WP-07: started - go\nWP-99: done -- no").summary == "go"
    assert parse_report("WP-08: started -- go").wp_id == "WP-08"
    assert parse_report("WP-100: started — go\r\n").wp_id == "WP-100"


@pytest.mark.parametrize("line", [
    "WP-07: finished — all good",         # unknown status
    "WP-7: started — bad id",
    "WP-07 started — no colon",
    "WP-07: started — " + "x" * 101,      # 101-character summary
    "WP-07: started — ",                   # empty summary
    "hello there",
    "",
])
def test_bad_status_or_101_char_summary_rejected(line: str) -> None:
    with pytest.raises(ReportError, match="first line must be"):
        parse_report(line)


def test_100_char_summary_accepted() -> None:
    assert len(parse_report("WP-07: started — " + "x" * 100).summary) == 100


def test_maps_to_k3_events_and_done_needs_merged() -> None:
    e = report_to_event(parse_report(f"WP-07: started {DASH} go"), "todo")
    assert e is not None and (e.id, e.event, e.by) == ("WP-07", "started", "lane:wp-07")
    assert validate_event(e) == []

    e = report_to_event(
        parse_report(f"WP-07: pr-open {DASH} Jira push\npr: #12\ntests: 14 passed"), "running")
    assert e is not None
    assert (e.event, e.ref, e.note) == ("pr_opened", "#12", "14 passed")
    e = report_to_event(parse_report(f"WP-07: pr-open {DASH} Jira push\npr: 12"), "running")
    assert e is not None and (e.ref, e.note) == ("#12", "Jira push")

    e = report_to_event(parse_report(f"WP-07: blocked {DASH} waiting\nquestion: which?"), "running")
    assert e is not None and (e.event, e.note) == ("blocked", "which?")
    e = report_to_event(parse_report(f"WP-07: blocked {DASH} waiting"), "running")
    assert e is not None and e.note == "waiting"
    e = report_to_event(parse_report(f"WP-07: needs-input {DASH} sure?\nquestion: A or B?"),
                        "running")
    assert e is not None and (e.event, e.note) == ("blocked", "needs-input: A or B?")
    e = report_to_event(parse_report(f"WP-07: failed {DASH} mypy red"), "running")
    assert e is not None and (e.event, e.note) == ("blocked", "failed: mypy red")

    # done: nothing until the PR has merged
    done = parse_report(f"WP-07: done {DASH} merged and tidy")
    assert report_to_event(done, "review") is None
    assert report_to_event(done, "running") is None
    assert report_to_event(done, "todo") is None
    e = report_to_event(done, "merged")
    assert e is not None and (e.event, e.by) == ("done", "lane:wp-07")


def test_note_is_capped_to_the_k3_limit() -> None:
    r = parse_report(f"WP-07: blocked {DASH} x\nquestion: " + "q" * 400)
    e = report_to_event(r, "running")
    assert e is not None and len(e.note) == 200 and validate_event(e) == []


def test_helper_ev_is_a_real_event() -> None:
    assert ev("WP-01", "started").id == "WP-01"
