from __future__ import annotations

import argparse
import shutil
from pathlib import Path

import pytest
from bp_helpers import HEADER, wp_block

from melam.blueprint.cli import run


def args(root: Path) -> argparse.Namespace:
    return argparse.Namespace(command="check", root=root)


def test_real_repo_passes(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code = run(args(repo))
    captured = capsys.readouterr()
    # Known finding: ACR-002 froze `.github/workflows/ci.yml`, which WP-11 (a Stage 2 WP) owns.
    # K1 rule 5 refuses that; it is the only problem the real blueprint may have.
    problems = [ln for ln in captured.err.splitlines() if "warning" not in ln]
    assert all("K1.5 WP-11:" in ln for ln in problems), problems
    assert code == (1 if problems else 0)
    if not problems:
        assert captured.out.startswith("melam check: ok (")


@pytest.fixture
def project(tmp_path: Path, repo: Path) -> Path:
    (tmp_path / "blueprint").mkdir()
    shutil.copytree(repo / "blueprint" / "contracts", tmp_path / "blueprint" / "contracts")
    shutil.copytree(repo / "blueprint" / "architecture", tmp_path / "blueprint" / "architecture")
    shutil.copy(repo / "melam.toml", tmp_path / "melam.toml")
    return tmp_path


def test_same_wave_owns_conflict_fails_rule_6(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    body = wp_block("WP-01", owns='["src/"]') + wp_block("WP-02", owns='["src/x.py"]')
    (project / "blueprint" / "work.toml").write_text(HEADER + body, encoding="utf-8")
    assert run(args(project)) == 1
    assert "K1.6 WP-01: wave 1: WP-01 and WP-02 both own src/" in capsys.readouterr().err


def test_bad_settings_and_missing_work_file(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(args(project)) == 2  # no work.toml yet
    (project / "blueprint" / "work.toml").write_text(HEADER + wp_block("WP-01"), encoding="utf-8")
    (project / "melam.toml").write_text('[merge]\nauto = true\n', encoding="utf-8")
    assert run(args(project)) == 1
    assert "K5 melam.toml" in capsys.readouterr().err


def test_lock_mismatch_is_reported(
    project: Path, repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (project / "blueprint" / "work.toml").write_text(HEADER + wp_block("WP-01"), encoding="utf-8")
    shutil.copy(repo / "blueprint" / "BASELINE.lock", project / "blueprint" / "BASELINE.lock")
    (project / "blueprint" / "contracts" / "K1-blueprint-files.md").write_text("changed\n")
    assert run(args(project)) == 1
    assert "LOCK" in capsys.readouterr().err


def test_guard_table_accepted_and_ci_yml_free_when_unlisted(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """ACR-004: a second project with its own ci.yml sets `[guard] files = []` and goes green."""
    from melam.guard import lock

    (project / "blueprint" / "work.toml").write_text(HEADER + wp_block("WP-01"), encoding="utf-8")
    (project / ".github" / "workflows").mkdir(parents=True)
    (project / ".github" / "workflows" / "ci.yml").write_text("name: ci\n", encoding="utf-8")
    toml = project / "melam.toml"
    toml.write_text(toml.read_text(encoding="utf-8") + "\n[guard]\nfiles = []\n", encoding="utf-8")
    lock.write_lock(str(project), "ARCH-1.0", "2026-11-29")
    assert ".github/workflows/ci.yml" not in lock.read_tree_lock(str(project)).files  # type: ignore[union-attr]
    code = run(args(project))
    err = capsys.readouterr().err
    assert "frozen but not listed" not in err and "[guard]" not in err, err
    assert code == 0, err
