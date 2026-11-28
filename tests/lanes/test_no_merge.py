from __future__ import annotations

from pathlib import Path

LANES = Path(__file__).resolve().parents[2] / "melam" / "lanes"

FORBIDDEN = ("pr merge", "git merge", "git push", '"merge"', "'merge'", '"push"', "'push'",
             "--auto", "--squash", "--admin", "enable-auto")


def test_source_has_no_merge_or_push_commands() -> None:
    files = sorted(LANES.glob("*.py"))
    assert len(files) >= 8, "the lanes package is not where the test expects it"
    hits = []
    for f in files:
        text = f.read_text(encoding="utf-8").lower()
        hits += [f"{f.name}: {needle}" for needle in FORBIDDEN if needle in text]
    assert hits == []
