from __future__ import annotations

import shutil
from datetime import datetime
from pathlib import Path

from retro_helpers import REPO, Repo, at, ev, write_events

from melam.events import Event
from melam.retro import metrics
from melam.retro.metrics import Context, Metric, compute


def ctx(tmp_path: Path, events: list[Event], now: datetime | None = None) -> Context:
    return Context(root=tmp_path, now=now or at(23), events=events)


# ---------------------------------------------------------------- 1. PRs per WP


def test_prs_per_wp_counts_second_pr(tmp_path: Path) -> None:
    events = [
        ev("WP-01", "pr_opened", at(10), ref="#1"),
        ev("WP-01", "pr_opened", at(11), ref="#2"),  # a "record" PR
        ev("WP-02", "pr_opened", at(10), ref="#3"),
        ev("WP-03", "pr_opened", at(10), ref="#4"),
        ev("WP-03", "dropped", at(11)),  # dropped: not counted
        ev("WP-04", "started", at(10)),  # no PR yet: not counted
    ]
    m = metrics.prs_per_wp(ctx(tmp_path, events))
    assert (m.value, m.n, m.passed, m.unit) == (1.5, 2, False, "PRs")
    assert (m.target, m.direction) == (1.2, "max")
    ok = metrics.prs_per_wp(ctx(tmp_path, [events[2]]))
    assert (ok.value, ok.passed) == (1.0, True)
    none = metrics.prs_per_wp(ctx(tmp_path, []))
    assert (none.value, none.passed, none.n) == (None, None, 0)


def test_prs_per_wp_notes_a_gh_difference(tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    events = [ev("WP-01", "pr_opened", at(10), ref="#1")]
    monkeypatch.setattr(metrics, "gh_pr_heads", lambda root: ["wp/WP-01-a", "wp/WP-01-b", "main"])
    assert "differ" in metrics.prs_per_wp(ctx(tmp_path, events)).note
    monkeypatch.setattr(metrics, "gh_pr_heads", lambda root: ["wp/WP-01-a"])
    assert "match" in metrics.prs_per_wp(ctx(tmp_path, events)).note
    monkeypatch.setattr(metrics, "gh_pr_heads", lambda root: None)
    assert "gh unavailable" in metrics.prs_per_wp(ctx(tmp_path, events)).note


# ---------------------------------------------------------------- 2. sync points


def test_sync_points_count_non_lane_events_and_blocks(tmp_path: Path) -> None:
    lane = "lane:wp-01"
    events = [
        ev("WP-01", "started", at(10), by=lane),  # the lane's own: free
        ev("WP-01", "pr_opened", at(11), ref="#1"),  # coordinator: 1
        ev("WP-01", "blocked", at(11, 5), by=lane),  # a block by the lane: 1
        ev("WP-01", "blocked", at(11, 6)),  # by coordinator: still one event, one point
        ev("WP-01", "merged", at(12), by="roshan", ref="#1"),  # 1
        ev("WP-02", "started", at(10)),  # 1
        ev("WP-02", "done", at(11)),  # 1
        ev("WP-03", "started", at(10)),  # not finished: ignored
    ]
    m = metrics.sync_points_per_wp(ctx(tmp_path, events))
    assert (m.value, m.n, m.passed) == (3.0, 2, True)  # WP-01: 4 points, WP-02: 2 -> mean 3
    assert (m.target, m.direction) == (4.0, "max")
    assert metrics.sync_points_per_wp(ctx(tmp_path, [events[0]])).value is None


# ---------------------------------------------------------------- 3. docs-only commits


def test_docs_only_share_excludes_inception_commits(tmp_path: Path) -> None:
    r = Repo(tmp_path)
    r.commit({"README.md": "r", "melam/a.py": "x"}, "docs: inception, excluded")
    r.commit({**r.lock(), "docs/x.md": "d"}, "first lock, excluded too")
    r.commit({"docs/a.md": "d"}, "docs only")
    r.commit({"melam/x.py": "x"}, "code")
    r.commit({"ROADMAP.md": "r"}, "roadmap only")
    r.commit({"blueprint/changes/ACR-001-x.md": "a", "melam/y.py": "y"}, "mixed")
    m = metrics.docs_only_commit_share(Context(root=tmp_path, now=at(23), events=[]))
    assert (m.value, m.n, m.passed, m.unit) == (50.0, 4, False, "%")
    assert (m.target, m.direction) == (10.0, "max")


def test_docs_only_share_within_target(tmp_path: Path) -> None:
    r = Repo(tmp_path)
    r.commit({**r.lock(), "melam/a.py": "x"}, "lock")
    for i in range(9):
        r.commit({f"melam/m{i}.py": "x"}, f"code {i}")
    r.commit({"notes.md": "n"}, "a note")
    m = metrics.docs_only_commit_share(Context(root=tmp_path, now=at(23), events=[]))
    assert (m.value, m.n, m.passed) == (10.0, 10, True)


# ---------------------------------------------------------------- 4. hand edits


def _generated_repo(tmp_path: Path) -> Repo:
    r = Repo(tmp_path)
    (tmp_path / "blueprint").mkdir()
    shutil.copy(REPO / "blueprint" / "work.toml", tmp_path / "blueprint" / "work.toml")
    from melam.retro import regen

    text = regen.regenerate(tmp_path, "ROADMAP.md")
    assert text is not None
    r.commit({"ROADMAP.md": text, "melam.toml": '[project]\nname = "Demo"\n[lanes]\nmax = 4\n'})
    return r


def test_hand_edit_detected_when_roadmap_differs_from_regeneration(tmp_path: Path) -> None:
    r = _generated_repo(tmp_path)
    clean = metrics.hand_edits_to_generated(Context(root=tmp_path, now=at(23), events=[]))
    assert (clean.value, clean.passed, clean.n) == (0.0, True, 1)
    # a status column that moved on is regenerated state, not a hand edit
    roadmap = (tmp_path / "ROADMAP.md").read_text(encoding="utf-8")
    moved = roadmap.replace(", todo)", ", merged)", 3)
    r.commit({"ROADMAP.md": moved}, "regenerated with newer state")
    assert metrics.hand_edits_to_generated(
        Context(root=tmp_path, now=at(23), events=[])
    ).value == 0.0
    edited = moved.replace(" roadmap\n", " roadmap (edited)\n", 1)
    r.commit({"ROADMAP.md": edited}, "hand")
    dirty = metrics.hand_edits_to_generated(Context(root=tmp_path, now=at(23), events=[]))
    assert (dirty.value, dirty.passed) == (1.0, False)
    assert "ROADMAP.md" in dirty.note


def test_generated_header_files_without_a_regenerator_are_noted(tmp_path: Path) -> None:
    r = _generated_repo(tmp_path)
    r.commit({"docs/gen.md": "<!-- generated by melam -->\nbody\n"})
    m = metrics.hand_edits_to_generated(Context(root=tmp_path, now=at(23), events=[]))
    assert m.value == 0.0 and "docs/gen.md" in m.note


def test_no_regenerator_is_not_available(tmp_path: Path) -> None:
    r = Repo(tmp_path)
    r.commit({"ROADMAP.md": "x"})
    m = metrics.hand_edits_to_generated(Context(root=tmp_path, now=at(23), events=[]))
    assert (m.value, m.passed) == (None, None) and "regenerat" in m.note


# ---------------------------------------------------------------- 5. baseline without ACR


def test_baseline_change_without_acr_file_is_a_violation(tmp_path: Path) -> None:
    r = Repo(tmp_path)
    r.commit({"melam/a.py": "x"}, "inception")
    r.merge_branch("wp/inception", r.lock("ARCH-1.0"), "first lock: never a violation")
    r.merge_branch("acr/ACR-001-ok", {**r.lock("ARCH-1.1"), "blueprint/changes/ACR-001-ok.md": "a"})
    ok = metrics.baseline_changes_without_acr(Context(root=tmp_path, now=at(23), events=[]))
    assert (ok.value, ok.n, ok.passed) == (0.0, 1, True)
    r.commit({**r.lock("ARCH-1.2")}, "direct lock bump, no ACR doc")
    r.merge_branch("wp/sneaky", r.lock("ARCH-1.3"), "merged lock bump without a doc")
    r.commit({**r.lock("ARCH-1.4"), "blueprint/changes/ACR-004-x.md": "a"}, "direct with doc")
    bad = metrics.baseline_changes_without_acr(Context(root=tmp_path, now=at(23), events=[]))
    assert (bad.value, bad.n, bad.passed) == (2.0, 4, False)
    assert bad.target == 0.0


def test_baseline_metric_is_na_before_any_lock(tmp_path: Path) -> None:
    Repo(tmp_path).commit({"a.py": "x"})
    m = metrics.baseline_changes_without_acr(Context(root=tmp_path, now=at(23), events=[]))
    assert (m.value, m.passed) == (None, None)


# ---------------------------------------------------------------- 6. lanes busy


def test_lanes_busy_is_time_weighted_overlap(tmp_path: Path) -> None:
    events = [
        ev("WP-01", "started", at(10)),
        ev("WP-01", "pr_opened", at(12), ref="#1"),  # 10:00-12:00
        ev("WP-02", "started", at(10)),
        ev("WP-02", "pr_opened", at(11), ref="#2"),  # 10:00-11:00
        ev("WP-03", "started", at(11)),  # open: runs to the window end (12:00)
        ev("WP-01", "merged", at(12), by="roshan", ref="#1"),
    ]
    m = metrics.lanes_busy(ctx(tmp_path, events, now=at(13)))
    assert (m.value, m.passed, m.unit) == (2.0, True, "lanes")  # (120 + 60 + 60) / 120
    assert (m.target, m.direction) == (2.0, "min")
    one = metrics.lanes_busy(ctx(tmp_path, [events[0], events[1], events[5]], now=at(13)))
    assert (one.value, one.passed) == (1.0, False)


def test_lanes_busy_needs_a_started_and_a_merged(tmp_path: Path) -> None:
    only_started = [ev("WP-01", "started", at(10))]
    assert metrics.lanes_busy(ctx(tmp_path, only_started)).value is None
    assert metrics.lanes_busy(ctx(tmp_path, [])).passed is None


def test_a_wp_done_without_a_pr_stops_being_busy(tmp_path: Path) -> None:
    events = [
        ev("WP-01", "started", at(10)),
        ev("WP-01", "done", at(10, 30)),
        ev("WP-02", "started", at(10)),
        ev("WP-02", "pr_opened", at(12), ref="#1"),
        ev("WP-02", "merged", at(12), by="roshan", ref="#1"),
    ]
    assert metrics.lanes_busy(ctx(tmp_path, events)).value == 1.25  # (30 + 120) / 120


# ---------------------------------------------------------------- 7. merge decisions


def _merges(*times: datetime, by: str = "roshan") -> list[Event]:
    return [ev(f"WP-{i + 1:02d}", "merged", t, by=by, ref=f"#{i + 1}") for i, t in enumerate(times)]


def test_merge_decision_uses_gaps_inside_a_sitting(tmp_path: Path) -> None:
    events = _merges(
        at(10, 0), at(10, 1), at(10, 2, 30), at(10, 4),  # gaps 60 s, 90 s, 90 s
        at(12, 0), at(12, 15),  # 15 min: the same sitting (K3: at most 15 min)
        at(14, 0),  # 1h45 later: a new sitting, no gap
    )
    m = metrics.median_merge_decision(ctx(tmp_path, events))
    assert (m.unit, m.n, m.target, m.direction) == ("min", 4, 2.0, "max")
    assert m.value == 1.5 and m.passed is True  # gaps 1.0, 1.5, 1.5, 15.0 -> median 1.5


def test_merge_decision_ignores_merges_not_recorded_by_roshan(tmp_path: Path) -> None:
    events = _merges(at(10, 0), at(10, 1), at(10, 2), at(10, 3), by="coordinator")
    m = metrics.median_merge_decision(ctx(tmp_path, events))
    assert m.value is None and "roshan" in m.note


def test_fewer_than_three_gaps_is_not_available(tmp_path: Path) -> None:
    m = metrics.median_merge_decision(ctx(tmp_path, _merges(at(10, 0), at(10, 1), at(10, 3))))
    assert (m.value, m.passed, m.n) == (None, None, 2)


def test_median_review_wait_is_a_note(tmp_path: Path) -> None:
    events = [
        ev("WP-01", "pr_opened", at(9, 0), ref="#1"),
        ev("WP-02", "pr_opened", at(9, 0), ref="#2"),
        ev("WP-03", "pr_opened", at(9, 0), ref="#3"),
        ev("WP-04", "pr_opened", at(9, 0), ref="#4"),
        *_merges(at(10, 0), at(10, 1), at(10, 2), at(10, 3)),
    ]
    m = metrics.median_merge_decision(ctx(tmp_path, events))
    assert "review wait" in m.note and "61.5 min" in m.note  # waits 60, 61, 62, 63


# ---------------------------------------------------------------- the lot


def test_each_metric_against_a_fixture_log_and_tmp_repo(tmp_path: Path) -> None:
    r = Repo(tmp_path)
    r.commit({"melam/a.py": "x"}, "inception")
    r.merge_branch("wp/inception", {**r.lock("ARCH-1.0"), "docs/i.md": "d"}, "first lock")
    r.commit({"docs/a.md": "d"}, "docs only")
    r.commit({"melam/b.py": "x"}, "code")
    r.merge_branch("acr/ACR-001-x", {**r.lock("ARCH-1.1"), "blueprint/changes/ACR-001-x.md": "a"})
    write_events(
        tmp_path,
        [
            ev("WP-01", "started", at(10), by="lane:wp-01"),
            ev("WP-02", "started", at(10), by="lane:wp-02"),
            ev("WP-01", "pr_opened", at(11), ref="#1"),
            ev("WP-02", "pr_opened", at(11, 30), ref="#2"),
            ev("WP-01", "merged", at(12, 0), by="roshan", ref="#1"),
            ev("WP-02", "merged", at(12, 1), by="roshan", ref="#2"),
            ev("WP-03", "merged", at(12, 2), by="roshan", ref="#3"),
            ev("WP-04", "merged", at(12, 3), by="roshan", ref="#4"),
        ],
    )
    got = compute(tmp_path, at(23))
    assert [m.id for m in got] == [
        "prs_per_wp", "sync_points_per_wp", "docs_only_commit_share",
        "hand_edits_to_generated", "baseline_changes_without_acr", "lanes_busy",
        "median_merge_decision",
    ]
    by_id: dict[str, Metric] = {m.id: m for m in got}
    assert by_id["prs_per_wp"].value == 1.0
    assert by_id["sync_points_per_wp"].value == 1.5  # WP-01 and WP-02: 2 each; WP-03, WP-04: 1
    assert by_id["docs_only_commit_share"].value == 33.33  # docs/a.md; b.py; the ACR commit
    assert by_id["hand_edits_to_generated"].n == 0  # no generated file in the tmp repo
    assert by_id["baseline_changes_without_acr"].value == 0.0
    assert by_id["lanes_busy"].value == 1.22  # (60 + 90) busy minutes over 10:00-12:03
    assert by_id["median_merge_decision"].value == 1.0 and by_id["median_merge_decision"].passed


def test_stage1_log_from_the_real_project_folds_sanely(tmp_path: Path) -> None:
    Repo(tmp_path).commit({"a.py": "x"})
    (tmp_path / ".melam").mkdir()
    shutil.copy(Path(__file__).parent / "fixtures" / "stage1-events.jsonl",
                tmp_path / ".melam" / "events.jsonl")
    by_id = {m.id: m for m in compute(tmp_path, at(23, day=29))}
    assert by_id["prs_per_wp"].value is None  # Stage 1 ran without PR events
    sync = by_id["sync_points_per_wp"]
    assert sync.n == 9 and round(sync.value or 0, 2) == 0.56
    assert by_id["lanes_busy"].value is None and by_id["median_merge_decision"].value is None


def _hand_edited_roadmap(tmp_path: Path, toml: str) -> Repo:
    r = _generated_repo(tmp_path)
    roadmap = (tmp_path / "ROADMAP.md").read_text(encoding="utf-8")
    mine = roadmap.replace(" roadmap\n", " roadmap (mine)\n", 1)
    r.commit({"ROADMAP.md": mine, "melam.toml": toml})
    return r


def test_retro_generated_files_opts_a_hand_maintained_file_out(tmp_path: Path) -> None:
    toml = '[project]\nname = "Demo"\nkey = "DEMO"\n[retro]\ngenerated_files = ["ROADMAP.md"]\n'
    _hand_edited_roadmap(tmp_path, toml)
    m = metrics.hand_edits_to_generated(Context(root=tmp_path, now=at(23), events=[]))
    assert m.value in (0.0, None) and "differs" not in m.note and m.passed is not False


def test_without_the_setting_the_hand_edit_is_still_reported(tmp_path: Path) -> None:
    _hand_edited_roadmap(tmp_path, '[project]\nname = "Demo"\n')
    m = metrics.hand_edits_to_generated(Context(root=tmp_path, now=at(23), events=[]))
    assert (m.value, m.passed) == (1.0, False)


def test_retro_generated_files_only_skips_the_named_file(tmp_path: Path) -> None:
    toml = '[project]\nname = "Demo"\nkey = "DEMO"\n[retro]\ngenerated_files = ["docs/gen.md"]\n'
    r = _hand_edited_roadmap(tmp_path, toml)
    r.commit({"docs/gen.md": "<!-- generated by melam -->\nbody\n"})
    m = metrics.hand_edits_to_generated(Context(root=tmp_path, now=at(23), events=[]))
    assert m.value == 1.0 and "ROADMAP.md" in m.note and "gen.md" not in m.note


def test_broken_melam_toml_does_not_crash_retro(tmp_path: Path) -> None:
    _hand_edited_roadmap(tmp_path, "[retro\n")
    m = metrics.hand_edits_to_generated(Context(root=tmp_path, now=at(23), events=[]))
    assert m.value == 1.0
