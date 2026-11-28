from __future__ import annotations

import pytest
from events_helpers import at, ev

from melam.events import make_event, validate_event


def test_make_event_stamps_local_time_to_the_second_with_offset() -> None:
    e = make_event("WP-13", "started", now=at(13, 5, 7).replace(microsecond=999))
    assert e.ts == "2026-11-28T13:05:07+05:30"
    assert (e.by, e.ref, e.note) == ("coordinator", "", "")


def test_make_event_default_now_has_an_offset() -> None:
    assert make_event("WP-13", "started").ts[-6] in "+-"


def test_valid_events_pass() -> None:
    ok = ev("WP-13", "pr_opened", by="lane:wp-13", ref="#12", note="14 tests")
    assert validate_event(ok) == []
    assert validate_event(ev("G1", "gate_passed", by="roshan", ref="#1")) == []
    assert validate_event(ev("ACR-003", "acr_opened", ref="ACR-003")) == []
    assert validate_event(ev("WP-07", "merged", ref="ede8297")) == []


@pytest.mark.parametrize(
    "note",
    [
        "see https://example.com",
        "mail me a@b.c",
        "x" * 201,
        "a host ending in .atlassian",
        "id " + "7" * 12 + " here",
        "token ghp_abc",
        "token ATATTabc",
        "line\nbreak",
        "tab\there",
    ],
)
def test_rejects_url_email_and_long_note(note: str) -> None:
    assert validate_event(ev("WP-13", "started", note=note))


def test_note_of_200_chars_is_fine() -> None:
    assert validate_event(ev("WP-13", "started", note="x" * 200)) == []


@pytest.mark.parametrize(
    "kwargs",
    [
        {"id": "WP-1", "event": "started"},
        {"id": "wp-13", "event": "started"},
        {"id": "WP-13", "event": "begun"},
        {"id": "WP-13", "event": "started", "by": "lane:WP_13"},
        {"id": "WP-13", "event": "started", "by": "bob"},
        {"id": "WP-13", "event": "merged", "ref": "pr12"},
        {"id": "WP-13", "event": "merged", "ref": "abc12"},
        {"id": "WP-13", "event": "merged", "ref": "ACR-1"},
        {"id": "WP-13", "event": "started", "ts": "yesterday"},
        {"id": "WP-13", "event": "started", "ts": "2026-11-28T13:00:00"},
    ],
)
def test_rejects_bad_fields(kwargs: dict[str, str]) -> None:
    assert validate_event(ev(**kwargs))


def test_event_kind_must_match_id_kind() -> None:
    assert validate_event(ev("WP-13", "gate_passed"))
    assert validate_event(ev("G1", "started"))
    assert validate_event(ev("WP-13", "acr_opened"))
    assert validate_event(ev("ACR-001", "merged"))
    assert validate_event(ev("ACR-001", "gate_passed"))
    assert validate_event(ev("G1", "acr_merged"))
