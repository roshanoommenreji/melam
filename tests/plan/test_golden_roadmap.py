"""Golden tests: the plan engine reproduces the Stage 1 ROADMAP (waves, critical path, width)."""

from __future__ import annotations

import argparse
import re
import shutil
from pathlib import Path

import pytest
from plan_helpers import CONTRACTS

from melam.blueprint.work import load_work
from melam.plan.cli import run
from melam.plan.plan import compute_plan
from melam.render.markdown import waves_table

EXPECTED_PATH = ["WP-01", "WP-02", "WP-03", "WP-06", "WP-08", "G1", "WP-10", "WP-14", "WP-20", "G2"]
FIXTURE = Path(__file__).parent / "fixtures" / "inception"
_ITEM = re.compile(r"\b(G\d+|WP-\d{2,3})\b")


def parse_roadmap(text: str) -> tuple[dict[str, int], list[str], int]:
    """Wave per id, critical path and width from either ROADMAP format (scratch or melam)."""
    waves: dict[str, int] = {}
    if "## Waves" in text:  # melam format: | 1 | WP-00 (M), WP-01 (L) | 6 |
        section = text.split("## Waves", 1)[1].split("\n## ", 1)[0]
        for line in section.splitlines():
            m = re.match(r"\|\s*(\d+)\s*\|([^|]*)\|", line)
            if m:
                for item in _ITEM.findall(m.group(2)):
                    waves[item] = int(m.group(1))
        path_line = text.split("## Critical path", 1)[1].strip().splitlines()[0]
        path = [p.strip() for p in path_line.split("->")]
        width = int(re.search(r"Width: (\d+)", text).group(1))  # type: ignore[union-attr]
    else:  # scratch format: | 7 | WP-07 | title | ...
        for line in text.splitlines():
            m = re.match(r"\|\s*(\d+)\s*\|\s*\**(G\d+|WP-\d{2,3})\**\s*\|", line)
            if m:
                waves[m.group(2)] = int(m.group(1))
        path = [
            p.strip() for p in
            re.search(r"\*\*Critical path:\*\* (.+)", text).group(1).split("→")  # type: ignore[union-attr]
        ]
        width = int(re.search(r"\*\*Width:\*\* (\d+)", text).group(1))  # type: ignore[union-attr]
    return waves, path, width


def check_against(work_file: Path, roadmap_file: Path, *, pinned: bool = True) -> None:
    plan = compute_plan(load_work(work_file), CONTRACTS)
    waves, path, width = parse_roadmap(roadmap_file.read_text(encoding="utf-8"))
    computed = {i: w.index for w in plan.waves for i in w.items}
    assert computed == waves
    assert list(plan.critical_path) == path
    assert plan.width == width
    if pinned:
        assert path == EXPECTED_PATH
        assert plan.width == 5
        assert len(plan.waves) == 10
    else:  # the real repo grows Stage 3 after G2: the Stage 1-2 path stays its prefix
        assert path[: len(EXPECTED_PATH)] == EXPECTED_PATH


def test_wave_table_matches_roadmap(repo: Path) -> None:
    check_against(repo / "blueprint" / "work.toml", repo / "ROADMAP.md", pinned=False)


def test_wave_table_matches_inception_fixture() -> None:
    check_against(FIXTURE / "work.toml", FIXTURE / "ROADMAP.md")


def test_rendered_waves_table_parses_back_to_the_same_waves(repo: Path) -> None:
    work = load_work(FIXTURE / "work.toml")
    plan = compute_plan(work, CONTRACTS)
    sizes = {w.id: w.size for w in work.wps}
    table = waves_table(plan.to_dict(), sizes)
    parsed, _, _ = parse_roadmap(table + "\n## Critical path\n\nA -> B\n\nWidth: 1")
    assert parsed == {i: w.index for w in plan.waves for i in w.items}


@pytest.fixture
def project(tmp_path: Path, repo: Path) -> Path:
    shutil.copytree(repo / "blueprint" / "contracts", tmp_path / "blueprint" / "contracts")
    shutil.copy(FIXTURE / "work.toml", tmp_path / "blueprint" / "work.toml")
    shutil.copy(repo / "melam.toml", tmp_path / "melam.toml")
    return tmp_path


def plan_args(root: Path, **kw: object) -> argparse.Namespace:
    values: dict[str, object] = {"json": False, "lanes": None, "write": True, "root": root}
    return argparse.Namespace(**{**values, **kw})


def test_write_twice_changes_nothing(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    roadmap = project / "ROADMAP.md"
    assert run(plan_args(project)) == 0
    assert "wrote ROADMAP.md" in capsys.readouterr().out
    first = roadmap.read_bytes()
    stamp = roadmap.stat().st_mtime_ns
    assert run(plan_args(project)) == 0
    assert "no change" in capsys.readouterr().out
    assert roadmap.read_bytes() == first and roadmap.stat().st_mtime_ns == stamp
    assert not (project / "ROADMAP.md.tmp").exists()
    assert b"\r" not in first and first.endswith(b"\n")


def test_written_roadmap_matches_the_plan(project: Path) -> None:
    run(plan_args(project))
    waves, path, width = parse_roadmap((project / "ROADMAP.md").read_text(encoding="utf-8"))
    assert path == EXPECTED_PATH and width == 5 and waves["G1"] == 6 and waves["WP-10"] == 7


def test_events_change_the_roadmap_states(project: Path) -> None:
    (project / ".melam").mkdir()
    (project / ".melam" / "events.jsonl").write_text(
        '{"id": "WP-00", "event": "done"}\nnot json\n', encoding="utf-8")
    run(plan_args(project))
    assert "WP-00 (M, done)" in (project / "ROADMAP.md").read_text(encoding="utf-8")


def test_lanes_override_changes_eta_only(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    run(plan_args(project, write=False, json=True, lanes=1))
    import json
    data = json.loads(capsys.readouterr().out)
    assert data["eta"]["lanes_max"] == 1 and data["eta"]["total_hours"] > 33


def test_bad_lanes_exits_2_and_missing_work_exits_2(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(plan_args(project, lanes=9, write=False)) == 2
    (project / "blueprint" / "work.toml").unlink()
    assert run(plan_args(project, write=False)) == 2
    err = capsys.readouterr().err.strip().splitlines()
    assert len(err) == 2 and all(line.startswith("melam plan:") for line in err)
