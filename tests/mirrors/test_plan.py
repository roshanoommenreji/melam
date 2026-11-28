from __future__ import annotations

from pathlib import Path

import pytest

from melam.mirrors import plan
from melam.mirrors.errors import MirrorError


def test_waves_kahn_layers_with_gates_and_contracts(repo: Path) -> None:
    work = plan.load_work(repo)
    waves = plan.compute_waves(work)
    # K1 / K2 are contract ids: they add no layer. G1 is a gate: WP-04 sits above it.
    assert waves == {"WP-01": 1, "WP-02": 2, "WP-03": 2, "G1": 3, "WP-04": 4}


def test_waves_reject_cycles_and_unknown_ids(repo: Path) -> None:
    f = repo / "blueprint" / "work.toml"
    text = f.read_text(encoding="utf-8")
    f.write_text(text.replace("needs = []", 'needs = ["WP-02"]', 1), encoding="utf-8")
    with pytest.raises(MirrorError, match="cycle"):
        plan.compute_waves(plan.load_work(repo))
    f.write_text(text.replace('needs = ["WP-01", "K1"]', 'needs = ["WP-99"]'), encoding="utf-8")
    with pytest.raises(MirrorError, match="WP-99"):
        plan.compute_waves(plan.load_work(repo))


def test_fold_events_skips_bad_lines(repo: Path) -> None:
    states, skipped = plan.fold_events(repo / ".melam" / "events.jsonl")
    assert states == {"WP-01": "merged", "WP-02": "done", "WP-03": "running"}
    assert skipped == 1
    assert plan.fold_events(repo / "nope.jsonl") == ({}, 0)


def test_page_specs_report_missing_sources(repo: Path) -> None:
    cfg = plan.load_config(repo)
    assert (cfg.jira_project, cfg.confluence_space) == ("MELAM", "MELAM")
    specs = plan.page_specs(repo, plan.load_work(repo))
    titles = [s.title for s in specs if s.body is not None]
    assert titles == [
        "Melam",
        "Method",
        "Architecture baseline ARCH-1.0 (proposed)",
        "System architecture",
        "K1: files",
        "K2: plan",
        "Low-level design",
        "C01 Alpha",
        "C02 Beta",
    ]
    missing = [s.source for s in specs if s.body is None]
    assert missing == [
        "docs/retro/2026-11-23-kaval-retrospective.md",
        "blueprint/architecture/platform.md",
        "blueprint/architecture/devops.md",
    ]
