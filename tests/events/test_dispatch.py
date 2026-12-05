"""WP-27: the top-level `melam event` and `melam status` take the WP-21 options and only route."""

from __future__ import annotations

from pathlib import Path

import pytest

from melam.cli import main


def test_event_repo_and_events_dir_through_the_dispatcher(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    coord = tmp_path / "coord"
    (coord / ".melam").mkdir(parents=True)
    (coord / "melam.toml").write_text('[project]\nname = "T"\n')
    monkeypatch.delenv("MELAM_EVENTS_DIR", raising=False)
    monkeypatch.chdir(coord)
    assert main(["event", "--repo", "pilot", "WP-01", "started"]) == 0
    log = coord / ".melam" / "events.jsonl"
    assert "pilot" in log.read_text(encoding="utf-8")
    other = tmp_path / "other.jsonl"
    other.write_text(log.read_text(encoding="utf-8"), encoding="utf-8")
    assert main(["event", "import", str(other), "--repo", "pilot2"]) == 0
    assert "imported 1 events" in capsys.readouterr().out
    assert main(["status", "--events-dir", str(coord / ".melam")]) == 0
