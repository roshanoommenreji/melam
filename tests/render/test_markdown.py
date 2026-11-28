from __future__ import annotations

import re
from pathlib import Path

import pytest
from render_helpers import SIZES, TITLES, sample_plan

from melam.blueprint.arch import load_architecture
from melam.render.markdown import architecture_markdown, roadmap_markdown, waves_table
from melam.render.text import RenderError


def test_waves_table_row_per_wave_with_hours() -> None:
    table = waves_table(sample_plan(), SIZES)
    assert table.splitlines() == [
        "## Waves",
        "",
        "| Wave | Items | Est. hours |",
        "|---|---|---|",
        "| 1 | WP-01 (S) | 1 |",
        "| 2 | WP-02 (L), WP-03 (M) | 5 |",
        "| 3 | G1 (gate) | 0 |",
    ]


def test_roadmap_has_no_timestamp_and_ends_with_one_newline() -> None:
    text = roadmap_markdown(sample_plan(), TITLES, SIZES, project="Test")
    assert text.endswith("\n") and not text.endswith("\n\n")
    assert "\r" not in text
    assert text.splitlines()[0] == "# Test roadmap"
    for section in ("## Waves", "## Critical path", "## Width and conflicts", "## Ready now",
                    "## ETA"):
        assert section in text
    assert "WP-01 -> WP-02 -> G1" in text
    assert "- Conflicts: none" in text
    assert "Ready now\n\nWP-01" in text
    assert not re.search(r"\b20\d\d-\d\d-\d\d\b", text)
    assert "Generated" in text and "do not edit" in text.lower()


def test_states_appended_to_items() -> None:
    text = waves_table(sample_plan(), SIZES, {"WP-01": "merged", "WP-02": "running"})
    assert "| 1 | WP-01 (S, merged) | 1 |" in text
    assert "| 2 | WP-02 (L, running), WP-03 (M, todo) | 5 |" in text
    assert "| 3 | G1 (gate, todo) | 0 |" in text


def test_conflicts_are_listed() -> None:
    plan = sample_plan()
    plan["conflicts"] = [{"wave": 2, "a": "WP-02", "b": "WP-03", "path": "src/"}]
    text = roadmap_markdown(plan, TITLES, SIZES)
    assert "- wave 2: WP-02 and WP-03 both own `src/`" in text
    assert "- Conflicts: 1" in text


def test_unsafe_title_is_refused() -> None:
    with pytest.raises(RenderError):
        roadmap_markdown(sample_plan(), {**TITLES, "WP-01": "mail me@x.y"}, SIZES)


def test_architecture_markdown_covers_components_and_flows(repo_root: Path) -> None:
    arch = load_architecture(repo_root / "blueprint" / "architecture" / "architecture.toml")
    text = architecture_markdown(arch)
    assert text.endswith("\n") and "\r" not in text
    assert "| C01 |" in text and "From a lane to main" in text
    assert text == architecture_markdown(arch)
