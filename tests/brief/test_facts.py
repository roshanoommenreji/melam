"""gather: the facts come from the folded events, the plan and git."""

from __future__ import annotations

import shutil
import subprocess
from datetime import datetime
from pathlib import Path

import pytest
from brief_helpers import IST, NOW, ev, make_project, ts, wp_toml, write_events

from melam.brief.facts import gather


def test_done_since_uses_timestamp_in_brief_header(tmp_path: Path) -> None:
    make_project(tmp_path)
    write_events(tmp_path, [
        ev("WP-01", "merged", at=ts(9), by="roshan", ref="#4"),
        ev("WP-04", "done", at=ts(13), by="coordinator"),
        ev("WP-05", "merged", at=ts(14), by="roshan", ref="#7"),
    ])
    since = datetime(2026, 11, 28, 12, 0, 0, tzinfo=IST)
    f = gather(tmp_path, since, now=NOW)
    assert f.done == ["WP-04", "WP-05 #7"]
    assert f.since == since


def test_without_a_previous_brief_done_lists_the_last_five_merged(tmp_path: Path) -> None:
    items = "".join(wp_toml(f"WP-{n:02d}") for n in range(1, 9))
    make_project(tmp_path, '[project]\nname = "T"\nkey = "TST"\n\n' + items)
    write_events(
        tmp_path, [ev(f"WP-{n:02d}", "merged", at=ts(n), ref=f"#{n}") for n in range(1, 9)]
    )
    f = gather(tmp_path, None, now=NOW)
    assert f.done == [f"WP-{n:02d} #{n}" for n in range(4, 9)]


def test_running_shows_lane_and_time_since_the_last_started(tmp_path: Path) -> None:
    make_project(tmp_path)
    write_events(tmp_path, [
        ev("WP-04", "started", at=ts(13, 50), by="lane:wp-04"),
        ev("WP-05", "started", at=ts(13, 0), by="lane:wp-05"),
        ev("WP-05", "blocked", at=ts(13, 30), note="stuck"),
        ev("WP-05", "unblocked", at=ts(13, 40)),
        ev("WP-05", "started", at=ts(13, 50), by="lane:wp-05b"),
    ])
    f = gather(tmp_path, None, now=NOW)
    assert f.running == ["WP-04 lane:wp-04 1h10m", "WP-05 lane:wp-05b 1h10m"]
    assert f.lanes_max == 4 and f.lanes_free == 2


def test_waiting_lists_review_acr_and_ready_gates(tmp_path: Path) -> None:
    make_project(tmp_path)
    write_events(tmp_path, [
        ev("WP-01", "merged", at=ts(9), ref="#1"),
        ev("WP-02", "pr_opened", at=ts(10), by="lane:wp-02", ref="#9"),
        ev("ACR-001", "acr_opened", at=ts(11), ref="ACR-001"),
        ev("ACR-002", "acr_merged", at=ts(11), ref="ACR-002"),
    ])
    assert gather(tmp_path, None, now=NOW).waiting == [
        "merge WP-02 #9", "ACR-001 open (red)",
    ]
    # G1 needs WP-01 and WP-02: once WP-02 is merged the gate waits on Roshan.
    write_events(tmp_path, [
        ev("WP-01", "merged", at=ts(9), ref="#1"),
        ev("WP-02", "merged", at=ts(10), ref="#9"),
    ])
    assert gather(tmp_path, None, now=NOW).waiting == ["gate G1"]
    write_events(tmp_path, [
        ev("WP-01", "merged"), ev("WP-02", "merged"), ev("G1", "gate_passed", by="roshan"),
    ])
    assert gather(tmp_path, None, now=NOW).waiting == []


def test_review_order_is_dependency_then_risk_then_size_then_id(tmp_path: Path) -> None:
    work = (
        '[project]\nname = "T"\nkey = "TST"\n\n'
        + wp_toml("WP-10", size="L")
        + wp_toml("WP-11", ("WP-10",), size="S")
        + wp_toml("WP-12", size="M", risk="high")
        + wp_toml("WP-13", size="M")
        + wp_toml("WP-14", size="S")
        + wp_toml("WP-15", size="S")
    )
    make_project(tmp_path, work)
    write_events(tmp_path, [
        ev(i, "pr_opened", at=ts(9 + n), ref=f"#{n + 1}")
        for n, i in enumerate(["WP-11", "WP-12", "WP-13", "WP-15", "WP-14", "WP-10"])
    ])
    got = gather(tmp_path, None, now=NOW).waiting
    assert [w.split()[1] for w in got] == [
        "WP-14", "WP-15", "WP-13", "WP-10", "WP-11", "WP-12",
    ]  # WP-11 is small but waits for its dependency WP-10 (large); high risk goes last


def test_next_ready_excludes_running_and_respects_free_lanes(tmp_path: Path) -> None:
    make_project(tmp_path, lanes_max=2)
    write_events(tmp_path, [
        ev("WP-01", "merged", ref="#1"),
        ev("WP-04", "started", at=ts(14), by="lane:wp-04"),
        ev("WP-05", "pr_opened", ref="#3"),
    ])
    f = gather(tmp_path, None, now=NOW)
    # ready = WP-02, WP-03 (WP-01 merged); WP-04 runs, WP-05 is in review; one lane is free
    assert f.lanes_free == 1
    assert f.next_ready == ["WP-02 Title WP-02", "+1 ready, no free lane"]
    assert not any("WP-04" in n or "WP-05" in n for n in f.next_ready)


def test_next_ready_never_lists_gates(tmp_path: Path) -> None:
    make_project(tmp_path)
    write_events(tmp_path, [ev("WP-01", "merged"), ev("WP-02", "merged")])
    f = gather(tmp_path, None, now=NOW)
    assert all(not n.startswith("G1") for n in f.next_ready)
    assert "gate G1" in f.waiting


def test_blocked_shows_last_note(tmp_path: Path) -> None:
    make_project(tmp_path)
    write_events(tmp_path, [
        ev("WP-04", "blocked", at=ts(10), note="first reason"),
        ev("WP-04", "unblocked", at=ts(11)),
        ev("WP-04", "blocked", at=ts(12), note="needs a contract answer"),
        ev("WP-05", "blocked", at=ts(12)),
    ])
    assert gather(tmp_path, None, now=NOW).blocked == [
        "WP-04: needs a contract answer", "WP-05",
    ]


def test_no_events_file_means_no_events_and_only_ready(tmp_path: Path) -> None:
    make_project(tmp_path)
    f = gather(tmp_path, None, now=NOW)
    assert f.no_events and f.done == [] and f.running == [] and f.blocked == []
    assert f.next_ready[0].startswith("WP-01")


def test_skipped_event_lines_are_counted(tmp_path: Path) -> None:
    make_project(tmp_path)
    write_events(tmp_path, [ev("WP-01", "merged")], extra_lines=("not json", '{"id": 1}'))
    assert gather(tmp_path, None, now=NOW).skipped_event_lines == 2


def test_missing_work_toml_degrades_with_a_note(tmp_path: Path) -> None:
    make_project(tmp_path, work=None)
    write_events(tmp_path, [ev("WP-04", "pr_opened", ref="#2")])
    f = gather(tmp_path, None, now=NOW)
    assert f.waiting == ["merge WP-04 #2"]
    assert f.next_ready == []
    assert any(n.startswith("plan unavailable") for n in f.notes)


needs_git = pytest.mark.skipif(shutil.which("git") is None, reason="git is not installed")


def _git(root: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=root, check=True, capture_output=True)


@needs_git
def test_git_branch_dirty_count_and_commits_since(tmp_path: Path) -> None:
    make_project(tmp_path)
    _git(tmp_path, "init", "-b", "wp/WP-99-x")
    _git(tmp_path, "config", "user.email", "t@example.invalid")
    _git(tmp_path, "config", "user.name", "T")
    (tmp_path / "a.txt").write_text("a", encoding="utf-8")
    _git(tmp_path, "add", "a.txt")
    _git(tmp_path, "commit", "--no-verify", "-m", "feat(WP-99): first thing")
    (tmp_path / "b.txt").write_text("b", encoding="utf-8")
    f = gather(tmp_path, datetime(2000, 1, 1, tzinfo=IST), now=NOW)
    assert f.git_available
    assert f.branch == "wp/WP-99-x"
    assert f.dirty_files == 3  # b.txt, melam.toml, blueprint/ (all untracked)
    assert any("feat(WP-99): first thing" in d for d in f.done)
