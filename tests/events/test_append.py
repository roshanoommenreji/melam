from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from events_helpers import ev

from melam.events import EventError, LockTimeout, append_event, read_events

REPO = Path(__file__).resolve().parents[2]


def test_appends_one_lf_terminated_json_line(tmp_path: Path) -> None:
    path = tmp_path / ".melam" / "events.jsonl"
    append_event(path, ev("WP-13", "started", by="lane:wp-13", note="héllo"))
    raw = path.read_bytes()
    assert raw.endswith(b"\n") and raw.count(b"\n") == 1 and b"\r" not in raw
    obj = json.loads(raw.decode("utf-8"))
    assert list(obj) == ["ts", "id", "event", "by", "ref", "note"]
    assert obj["note"] == "héllo"  # ensure_ascii=False


def test_partial_last_line_is_fenced_and_skipped(tmp_path: Path) -> None:
    path = tmp_path / "events.jsonl"
    append_event(path, ev("WP-13", "started"))
    with path.open("ab") as fh:
        fh.write(b'{"ts": "2026-11-28T13:00')  # a crashed writer
    append_event(path, ev("WP-13", "pr_opened", ref="#3"))
    res = read_events(path)
    assert [e.event for e in res.events] == ["started", "pr_opened"]
    assert res.skipped == 1


def test_lock_timeout_after_five_seconds_exits_2(tmp_path: Path) -> None:
    path = tmp_path / "events.jsonl"
    (tmp_path / "events.lock").write_text("")
    with pytest.raises(LockTimeout) as err:
        append_event(path, ev("WP-13", "started"), timeout=0.2)
    assert "events.lock" in str(err.value) and "no melam process" in str(err.value)
    assert not path.exists()
    assert (tmp_path / "events.lock").exists()  # never broken automatically


def test_lock_removed_after_success_and_after_error(tmp_path: Path) -> None:
    path = tmp_path / "events.jsonl"
    append_event(path, ev("WP-13", "started"))
    assert not (tmp_path / "events.lock").exists()
    with pytest.raises(EventError):
        append_event(path, ev("WP-13", "gate_passed"))  # invalid: nothing taken, nothing left
    assert not (tmp_path / "events.lock").exists()
    # an error while holding the lock (log path is a directory) still releases it
    bad = tmp_path / "dir.jsonl"
    bad.mkdir()
    with pytest.raises(EventError):
        append_event(bad, ev("WP-13", "started"))
    assert not (tmp_path / "events.lock").exists()


def test_invalid_event_writes_nothing(tmp_path: Path) -> None:
    path = tmp_path / ".melam" / "events.jsonl"
    with pytest.raises(EventError):
        append_event(path, ev("WP-13", "started", note="http://x"))
    assert not path.exists()


_CHILD = """
import sys
from melam.events import Event, append_event
from pathlib import Path
who, n, path = sys.argv[1], int(sys.argv[2]), Path(sys.argv[3])
for i in range(n):
    append_event(path, Event("2026-11-28T13:00:00+05:30", "WP-13", "ready", "lane:" + who, "",
                             ("n" + str(i)) * 40), timeout=30)
"""


def test_two_processes_append_without_interleaving(tmp_path: Path) -> None:
    path = tmp_path / ".melam" / "events.jsonl"
    env = {**os.environ, "PYTHONPATH": str(REPO)}
    procs = [
        subprocess.Popen([sys.executable, "-c", _CHILD, who, "20", str(path)], env=env)
        for who in ("a", "b")
    ]
    assert [p.wait(timeout=120) for p in procs] == [0, 0]
    res = read_events(path)
    assert res.skipped == 0
    assert len(res.events) == 40
    assert sum(e.by == "lane:a" for e in res.events) == 20
    assert not (path.parent / "events.lock").exists()
