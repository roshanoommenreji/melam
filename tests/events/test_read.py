from __future__ import annotations

from pathlib import Path

from melam.events import read_events

GOOD = (
    b'{"ts": "2026-11-28T13:00:00+05:30", "id": "WP-13", "event": "started", '
    b'"by": "coordinator", "ref": "", "note": ""}'
)


def test_missing_file_gives_no_events(tmp_path: Path) -> None:
    res = read_events(tmp_path / "nope.jsonl")
    assert (res.events, res.skipped) == ([], 0)


def test_skips_malformed_lines_and_counts_them(tmp_path: Path) -> None:
    p = tmp_path / "e.jsonl"
    unknown = GOOD.replace(b"started", b"begun")
    wrong_type = GOOD.replace(b'"note": ""', b'"note": 5')
    p.write_bytes(
        b"\n".join([GOOD, b"", b"{", b"[1]", unknown, wrong_type, b"\xff", GOOD + b"\r", b"   "])
        + b"\n"
    )
    res = read_events(p)
    assert len(res.events) == 2  # blank lines ignored, a trailing CR tolerated
    assert res.skipped == 5


def test_reads_without_taking_the_lock(tmp_path: Path) -> None:
    p = tmp_path / "e.jsonl"
    p.write_bytes(GOOD + b"\n")
    (tmp_path / "events.lock").write_text("")  # readers never take the lock
    assert len(read_events(p).events) == 1
