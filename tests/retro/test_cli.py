from __future__ import annotations

import argparse
import json
from pathlib import Path

import pytest
from retro_helpers import Repo, at, ev, write_events

from melam.retro import cli


def _args(json_out: bool = False, write: bool = False) -> argparse.Namespace:
    return argparse.Namespace(command="retro", json=json_out, write=write)


def test_no_events_file_gives_na_not_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    Repo(tmp_path).commit({"a.py": "x"})
    monkeypatch.chdir(tmp_path)
    assert cli.run(_args()) == 0
    out = capsys.readouterr().out
    assert "n/a" in out and "Demo" in out
    assert cli.run(_args(json_out=True)) == 0
    obj = json.loads(capsys.readouterr().out)
    values = {m["id"]: m["value"] for m in obj["metrics"]}
    for na in ("prs_per_wp", "sync_points_per_wp", "lanes_busy", "median_merge_decision"):
        assert values[na] is None


def test_not_a_git_repo_exits_2(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "melam.toml").write_text('[project]\nname = "Demo"\n')
    monkeypatch.chdir(tmp_path)
    assert cli.run(_args()) == 2
    err = capsys.readouterr().err
    assert "not a git repository" in err and len(err.strip().splitlines()) == 1


def test_no_melam_toml_exits_2(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    assert cli.run(_args()) == 2
    assert "melam.toml" in capsys.readouterr().err


def test_a_missed_target_is_still_exit_0(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    Repo(tmp_path).commit({"a.py": "x"})
    write_events(tmp_path, [ev("WP-01", "pr_opened", at(10), ref="#1"),
                            ev("WP-01", "pr_opened", at(11), ref="#2")])
    monkeypatch.chdir(tmp_path)
    assert cli.run(_args()) == 0
    out = capsys.readouterr().out
    assert "- prs_per_wp" in out.splitlines()[-1] or "- prs_per_wp" in out


def test_write_saves_a_dated_retro_file_in_the_repo(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    Repo(tmp_path).commit({"a.py": "x"})
    monkeypatch.chdir(tmp_path)
    assert cli.run(_args(write=True)) == 0
    files = list((tmp_path / "docs" / "retro").glob("*-retro.md"))
    assert len(files) == 1 and files[0].name[:2] == "20"
    assert "# " in files[0].read_text(encoding="utf-8")
    assert "docs/retro/" in capsys.readouterr().out
    assert b"\r" not in files[0].read_bytes()


def test_skipped_event_lines_are_reported(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    Repo(tmp_path).commit({"a.py": "x"})
    (tmp_path / ".melam").mkdir()
    (tmp_path / ".melam" / "events.jsonl").write_bytes(b"junk\n")
    monkeypatch.chdir(tmp_path)
    assert cli.run(_args(json_out=True)) == 0
    assert json.loads(capsys.readouterr().out)["skipped_event_lines"] == 1


def test_main_parses_argv(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    Repo(tmp_path).commit({"a.py": "x"})
    monkeypatch.chdir(tmp_path)
    assert cli.main(["--json"]) == 0
    assert json.loads(capsys.readouterr().out)["version"] == 1
