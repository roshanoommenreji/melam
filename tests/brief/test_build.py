"""write_brief and run: the file, the exit codes and the degraded modes."""

from __future__ import annotations

import argparse
import subprocess
from pathlib import Path

import pytest
from brief_helpers import NOW, ev, make_project, ts, write_events

from melam.brief import build
from melam.brief.build import run, write_brief


def args() -> argparse.Namespace:
    return argparse.Namespace(command="brief", wp=None)


def test_no_events_file_still_writes_brief(tmp_path: Path) -> None:
    make_project(tmp_path)
    path = write_brief(tmp_path, now=NOW)
    text = path.read_text(encoding="utf-8")
    assert path == tmp_path / ".melam" / "brief.md"
    assert text.splitlines()[0] == "<!-- generated 2026-11-28T15:00:00+05:30 -->"
    assert "No events yet" in text
    assert "WP-01" in text


def test_malformed_event_lines_are_counted_not_fatal(tmp_path: Path) -> None:
    make_project(tmp_path)
    write_events(tmp_path, [ev("WP-01", "merged", ref="#1")], extra_lines=("garbage", "{"))
    text = write_brief(tmp_path, now=NOW).read_text(encoding="utf-8")
    assert "2 malformed event lines skipped" in text


def test_missing_git_degrades_with_one_footer_line(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    make_project(tmp_path)

    def no_git(*a: object, **k: object) -> None:
        raise FileNotFoundError("git")

    monkeypatch.setattr(subprocess, "run", no_git)
    text = write_brief(tmp_path, now=NOW).read_text(encoding="utf-8")
    assert len([ln for ln in text.splitlines() if "git" in ln.lower()]) == 1
    assert "branch" not in text.splitlines()[1]


def test_since_comes_from_the_previous_brief_header(tmp_path: Path) -> None:
    make_project(tmp_path)
    write_events(tmp_path, [
        ev("WP-01", "merged", at=ts(9), ref="#1"),
        ev("WP-04", "merged", at=ts(14), ref="#2"),
    ])
    (tmp_path / ".melam" / "brief.md").write_text(
        f"<!-- generated {ts(12)} -->\nold\n", encoding="utf-8"
    )
    text = write_brief(tmp_path, now=NOW).read_text(encoding="utf-8")
    assert "WP-04 #2" in text and "WP-01 #1" not in text


def test_same_state_gives_the_same_brief_file(tmp_path: Path) -> None:
    make_project(tmp_path)
    write_events(tmp_path, [ev("WP-01", "merged", ref="#1")])
    first = write_brief(tmp_path, now=NOW).read_text(encoding="utf-8")
    (tmp_path / ".melam" / "brief.md").unlink()
    assert write_brief(tmp_path, now=NOW).read_text(encoding="utf-8") == first


def test_run_prints_at_most_30_lines_and_writes_the_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    make_project(tmp_path)
    write_events(tmp_path, [ev(f"WP-{n:02d}", "blocked", note="x") for n in range(1, 9)])
    monkeypatch.chdir(tmp_path)
    assert run(args()) == 0
    out = capsys.readouterr().out
    assert 1 < len(out.splitlines()) <= 30
    assert out == (tmp_path / ".melam" / "brief.md").read_text(encoding="utf-8")


def test_run_from_a_subfolder_finds_the_project(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    make_project(tmp_path)
    (tmp_path / "deep" / "er").mkdir(parents=True)
    monkeypatch.chdir(tmp_path / "deep" / "er")
    assert run(args()) == 0
    assert (tmp_path / ".melam" / "brief.md").is_file()


def test_run_without_melam_toml_is_exit_2(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    assert run(args()) == 2
    cap = capsys.readouterr()
    assert cap.out == "" and "melam.toml" in cap.err and "Traceback" not in cap.err


def test_run_exit_1_when_the_brief_cannot_be_written(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    make_project(tmp_path)
    (tmp_path / ".melam" / "brief.md").mkdir(parents=True)  # a folder where the file belongs
    monkeypatch.chdir(tmp_path)
    assert run(args()) == 1
    err = capsys.readouterr().err
    assert err.startswith("cannot write .melam/brief.md:") and "Traceback" not in err


def test_run_with_an_invalid_melam_toml_still_writes_a_degraded_brief(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    make_project(tmp_path)
    (tmp_path / "melam.toml").write_text("[lanes]\nmax = 99\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    assert run(args()) == 0
    assert "melam.toml" in (tmp_path / ".melam" / "brief.md").read_text(encoding="utf-8")


def test_main_takes_no_arguments(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    make_project(tmp_path)
    monkeypatch.chdir(tmp_path)
    assert build.main([]) == 0
