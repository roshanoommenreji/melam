"""Brief WP-13 tests: the log under real concurrency, damage, and the CLI exit codes."""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

import pytest
from events_helpers import ev

from melam.events import append_event, cli, read_events

REPO = Path(__file__).resolve().parents[2]
_CHILD = """
import sys
from melam.events import Event, append_event
from pathlib import Path
who, n, path = sys.argv[1], int(sys.argv[2]), Path(sys.argv[3])
for i in range(n):
    append_event(path, Event("2026-11-28T13:00:00+05:30", "WP-13", "ready", "lane:" + who, "",
                             "x" * 150), timeout=30)
"""


def test_concurrent_appends_never_interleave(tmp_path: Path) -> None:
    path = tmp_path / ".melam" / "events.jsonl"
    env = {**os.environ, "PYTHONPATH": str(REPO)}
    procs = [
        subprocess.Popen([sys.executable, "-c", _CHILD, who, "25", str(path)], env=env)
        for who in ("a", "b")
    ]
    assert [p.wait(timeout=120) for p in procs] == [0, 0]
    lines = path.read_bytes().split(b"\n")
    assert lines[-1] == b"" and len(lines) == 51
    res = read_events(path)
    assert (len(res.events), res.skipped) == (50, 0)


def test_malformed_line_is_skipped_and_counted(tmp_path: Path) -> None:
    path = tmp_path / "events.jsonl"
    append_event(path, ev("WP-13", "started"))
    with path.open("ab") as fh:
        fh.write(b"not json\n")
        fh.write(b'{"ts": "2026-11-28T13:00:00+05:30", "id": "WP-13"}\n')
        fh.write(b"\xff\xfe\n")
    append_event(path, ev("WP-13", "pr_opened", ref="#3"))
    res = read_events(path)
    assert [e.event for e in res.events] == ["started", "pr_opened"]
    assert res.skipped == 3


def test_lock_timeout_exits_2_with_one_line(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "melam.toml").write_text('[project]\nname = "T"\n')
    (tmp_path / ".melam").mkdir()
    (tmp_path / ".melam" / "events.lock").write_text("")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(cli, "LOCK_TIMEOUT", 0.2)
    args = argparse.Namespace(
        command="event", id="WP-13", event="started", by="coordinator", ref="", note=""
    )
    assert cli.run(args) == 2
    out = capsys.readouterr()
    assert out.out == ""
    lines = out.err.strip().splitlines()
    assert len(lines) == 1 and "events.lock" in lines[0] and "Traceback" not in out.err
