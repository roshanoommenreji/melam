from __future__ import annotations

import argparse
import json
from pathlib import Path

import pytest

from melam.events import cli, read_events


@pytest.fixture
def proj(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    (tmp_path / "melam.toml").write_text('[project]\nname = "T"\n')
    (tmp_path / "blueprint" / "changes").mkdir(parents=True)
    (tmp_path / "blueprint" / "work.toml").write_text(
        '[[wp]]\nid = "WP-01"\n[[wp]]\nid = "WP-02"\n[[gate]]\nid = "G1"\n'
    )
    (tmp_path / "blueprint" / "changes" / "ACR-007-thing.md").write_text("x")
    monkeypatch.chdir(tmp_path)
    return tmp_path


def _ev(id: str, event: str, **kw: str) -> argparse.Namespace:
    d = {"command": "event", "id": id, "event": event, "by": "coordinator", "ref": "", "note": ""}
    return argparse.Namespace(**{**d, **kw})


def _status(json_out: bool) -> argparse.Namespace:
    return argparse.Namespace(command="status", json=json_out)


def test_event_then_status_round_trip(proj: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.run(_ev("WP-01", "started", by="lane:wp-01")) == 0
    assert cli.run(_ev("WP-01", "pr_opened", ref="#3", note="ok")) == 0
    capsys.readouterr()
    assert cli.run(_status(True)) == 0
    obj = json.loads(capsys.readouterr().out)
    states = {i["id"]: i["state"] for i in obj["items"]}
    assert states == {"WP-01": "review", "WP-02": "todo", "G1": "todo", "ACR-007": "todo"}
    assert len(read_events(proj / ".melam" / "events.jsonl").events) == 2


def test_status_without_a_log_lists_everything_as_todo(
    proj: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.run(_status(False)) == 0
    out = capsys.readouterr().out
    assert out.count("todo") == 4 and not (proj / ".melam").exists()


def test_status_counts_malformed_lines_without_changing_exit(
    proj: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (proj / ".melam").mkdir()
    (proj / ".melam" / "events.jsonl").write_bytes(b"junk\n")
    assert cli.run(_status(False)) == 0
    assert "skipped 1 malformed line(s)" in capsys.readouterr().out


def test_bad_argument_is_one_line_exit_2_and_nothing_written(
    proj: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.run(_ev("WP-1", "started")) == 2
    err = capsys.readouterr().err
    assert len(err.strip().splitlines()) == 1 and "Traceback" not in err
    assert not (proj / ".melam" / "events.jsonl").exists()


def test_lane_done_before_merge_is_refused_exit_1(
    proj: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.run(_ev("WP-01", "pr_opened", ref="#3")) == 0
    capsys.readouterr()
    assert cli.run(_ev("WP-01", "done", by="lane:wp-01")) == 1
    err = capsys.readouterr().err
    assert "merged" in err and len(err.strip().splitlines()) == 1
    assert cli.run(_ev("WP-01", "merged", by="roshan", ref="#3")) == 0
    assert cli.run(_ev("WP-01", "done", by="lane:wp-01")) == 0


def test_no_melam_toml_exits_2(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    assert cli.run(_status(False)) == 2
    assert "melam.toml" in capsys.readouterr().err


def test_main_parses_argv(proj: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["event", "WP-02", "started", "--by", "lane:wp-02", "--note", "hi"]) == 0
    capsys.readouterr()
    assert cli.main(["status", "--json"]) == 0
    items = json.loads(capsys.readouterr().out)["items"]
    wp2 = next(i for i in items if i["id"] == "WP-02")
    assert (wp2["state"], wp2["by"], wp2["note"]) == ("running", "lane:wp-02", "hi")
    assert cli.main(["event", "WP-02"]) == 2  # usage error, not a traceback
