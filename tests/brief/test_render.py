"""render_brief: fit in 30 lines, collapse overflow, same facts give the same text."""

from __future__ import annotations

from melam.brief.facts import Facts
from melam.brief.render import render_brief


def facts(**over: object) -> Facts:
    base: dict[str, object] = {
        "project": "Test", "generated": "2026-11-28T15:00:00+05:30", "branch": "wp/WP-15-x",
        "dirty_files": 2, "lanes_max": 4, "lanes_free": 4,
    }
    base.update(over)
    return Facts(**base)  # type: ignore[arg-type]


def items(prefix: str, n: int) -> list[str]:
    return [f"{prefix}-{i:03d}" for i in range(n)]


def test_brief_never_exceeds_30_lines() -> None:
    f = facts(
        done=items("D", 9), running=items("R", 8), waiting=items("W", 12),
        next_ready=items("N", 7), blocked=items("B", 10), skipped_event_lines=3,
    )
    assert len(render_brief(f).splitlines()) <= 30


def test_never_exceeds_30_lines_with_many_items() -> None:
    f = facts(
        done=items("D", 500), running=items("R", 500), waiting=items("W", 500),
        next_ready=items("N", 500), blocked=items("B", 500), skipped_event_lines=9,
        git_available=False, notes=["plan unavailable: x", "melam.toml unreadable"],
    )
    text = render_brief(f)
    assert len(text.splitlines()) <= 30
    assert "more (melam status)" in text


def test_a_smaller_limit_is_still_respected() -> None:
    f = facts(done=items("D", 30), waiting=items("W", 30))
    assert len(render_brief(f, max_lines=12).splitlines()) <= 12


def test_overflow_collapses_to_plus_n_more() -> None:
    lines = render_brief(facts(waiting=items("W", 10))).splitlines()
    shown = [ln for ln in lines if "W-0" in ln]
    assert len(shown) == 5  # at most 6 item lines; the sixth is the collapse line
    assert "  - +5 more (melam status)" in lines


def test_a_section_that_fits_is_not_collapsed() -> None:
    text = render_brief(facts(waiting=items("W", 6)))
    assert "more (melam status)" not in text
    assert len([ln for ln in text.splitlines() if "W-0" in ln]) == 6


def test_empty_section_shows_none_on_its_heading_line() -> None:
    lines = render_brief(facts(blocked=[])).splitlines()
    assert "Blocked: none" in lines
    assert "Waiting on Roshan: none" in lines


def test_same_state_gives_identical_brief() -> None:
    a = facts(done=["WP-01 #1"], running=["WP-02 lane:wp-02 5m"], waiting=["merge WP-03 #4"])
    b = facts(done=["WP-01 #1"], running=["WP-02 lane:wp-02 5m"], waiting=["merge WP-03 #4"])
    assert render_brief(a) == render_brief(b)


def test_header_is_the_generated_marker_then_branch_and_dirty_count() -> None:
    lines = render_brief(facts()).splitlines()
    assert lines[0] == "<!-- generated 2026-11-28T15:00:00+05:30 -->"
    assert lines[1] == "# Test resume brief — branch wp/WP-15-x, 2 uncommitted files"
    assert "1 uncommitted file" in render_brief(facts(dirty_files=1)).splitlines()[1]


def test_running_and_next_headings_count_lanes() -> None:
    f = facts(running=["WP-02 lane:wp-02 5m"], lanes_free=3, next_ready=["WP-04 Title"])
    lines = render_brief(f).splitlines()
    assert "Running (1 of 4 lanes):" in lines
    assert "Next ready (3 lanes free):" in lines


def test_no_events_shows_a_line_and_only_the_next_ready() -> None:
    f = facts(no_events=True, next_ready=["WP-01 Title"])
    text = render_brief(f)
    assert "No events yet" in text
    assert "Next ready (4 lanes free):" in text
    for heading in ("Done", "Running", "Waiting", "Blocked"):
        assert heading not in text


def test_footer_notes_skipped_lines_and_missing_git() -> None:
    text = render_brief(facts(skipped_event_lines=3, git_available=False))
    assert "3 malformed event lines skipped" in text
    git_lines = [ln for ln in text.splitlines() if "git" in ln.lower()]
    assert len(git_lines) == 1
    assert "branch" not in text.splitlines()[1]


def test_item_text_is_one_line() -> None:
    text = render_brief(facts(blocked=["WP-01: a\nb  c"]))
    assert "  - WP-01: a b c" in text.splitlines()
