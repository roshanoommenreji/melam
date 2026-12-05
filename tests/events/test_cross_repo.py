from __future__ import annotations

import argparse
import json
from pathlib import Path

import pytest

from melam.events import cli, make_event, read_events, repo_of, tag_repo
from melam.events.model import EventError


def _ev(id: str, event: str, **kw: object) -> argparse.Namespace:
    d: dict[str, object] = {
        "command": "event", "id": id, "event": event, "by": "coordinator", "ref": "",
        "note": "", "repo": "", "events_dir": None,
    }
    return argparse.Namespace(**{**d, **kw})


@pytest.fixture
def two(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    coord = tmp_path / "coord"
    other = tmp_path / "other"
    coord.mkdir()
    other.mkdir()
    (coord / "melam.toml").write_text('[project]\nname = "T"\n')
    (coord / "blueprint").mkdir()
    (coord / "blueprint" / "work.toml").write_text('[[wp]]\nid = "WP-01"\n')
    (other / "melam.toml").write_text('[project]\nname = "O"\n')
    monkeypatch.delenv("MELAM_EVENTS_DIR", raising=False)
    return coord, other


def test_tag_and_read_back() -> None:
    note = tag_repo("14 tests", "pilot")
    assert note == "[repo:pilot] 14 tests"
    assert repo_of(make_event("WP-01", "started", note=note)) == "pilot"
    assert repo_of(make_event("WP-01", "started", note="plain")) == ""


def test_bad_repo_name() -> None:
    with pytest.raises(EventError):
        tag_repo("", "a b/c")


def test_repo_flag_recorded(two: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch) -> None:
    coord, _ = two
    monkeypatch.chdir(coord)
    assert cli.main(["event", "WP-01", "pr_opened", "--repo", "pilot", "--ref", "#26"]) == 0
    e = read_events(coord / ".melam" / "events.jsonl").events[0]
    assert repo_of(e) == "pilot" and e.ref == "#26"
    assert list(json.loads((coord / ".melam" / "events.jsonl").read_text())) == [
        "ts", "id", "event", "by", "ref", "note"]


def test_env_var_routes_to_coordinator_log(
    two: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    coord, other = two
    monkeypatch.setenv("MELAM_EVENTS_DIR", str(coord / ".melam"))
    monkeypatch.chdir(other)
    assert cli.main(["event", "WP-01", "started", "--repo", "other"]) == 0
    assert not (other / ".melam").exists()
    capsys.readouterr()
    assert cli.main(["status", "--json"]) == 0
    items = {i["id"]: i["state"] for i in json.loads(capsys.readouterr().out)["items"]}
    assert items == {"WP-01": "running"}


def test_flag_beats_env_and_works_without_project(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    bare = tmp_path / "bare"
    bare.mkdir()
    monkeypatch.chdir(bare)
    monkeypatch.setenv("MELAM_EVENTS_DIR", str(tmp_path / "env"))
    d = tmp_path / "flag" / ".melam"
    assert cli.main(["event", "WP-01", "started", "--events-dir", str(d)]) == 0
    assert (d / "events.jsonl").is_file() and not (tmp_path / "env").exists()
    assert cli.main(["status", "--events-dir", str(d)]) == 0
    assert "WP-01" in capsys.readouterr().out


def test_no_project_no_dir_is_exit_2(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("MELAM_EVENTS_DIR", raising=False)
    assert cli.main(["event", "WP-01", "started"]) == 2
    assert "melam.toml" in capsys.readouterr().err


def test_import_pilot_log_then_retro_reads_it(
    two: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    coord, other = two
    src = other / ".melam" / "events.jsonl"
    src.parent.mkdir()
    lines = [
        json.dumps(make_event("WP-01", "started", by="lane:a").__dict__),
        json.dumps(make_event("WP-01", "pr_opened", ref="#3", note="x").__dict__),
        "not json",
    ]
    src.write_text("\n".join(lines) + "\n")
    monkeypatch.chdir(coord)
    assert cli.main(["import", str(src), "--repo", "pilot"]) == 0
    got = read_events(coord / ".melam" / "events.jsonl").events
    assert [repo_of(e) for e in got] == ["pilot", "pilot"]
    assert got[1].note == "[repo:pilot] x" and got[1].ref == "#3"
    from datetime import datetime

    from melam.retro.metrics import build_context
    assert len(build_context(coord, datetime.now().astimezone()).events) == 2
    assert cli.main(["import", str(other / "missing.jsonl"), "--repo", "pilot"]) == 2
