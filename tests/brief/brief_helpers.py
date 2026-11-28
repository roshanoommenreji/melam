"""Build a tiny Melam project on disk for the brief tests (unique module name for importlib)."""

from __future__ import annotations

import json
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

from melam.events import Event

IST = timezone(timedelta(hours=5, minutes=30))
NOW = datetime(2026, 11, 28, 15, 0, 0, tzinfo=IST)


def ts(hour: int, minute: int = 0, day: int = 28) -> str:
    return datetime(2026, 11, day, hour, minute, 0, tzinfo=IST).isoformat()


def ev(
    id: str,
    event: str,
    *,
    at: str | None = None,
    by: str = "coordinator",
    ref: str = "",
    note: str = "",
) -> Event:
    return Event(ts=at or ts(13), id=id, event=event, by=by, ref=ref, note=note)


def wp_toml(
    wid: str, needs: tuple[str, ...] = (), size: str = "S", risk: str = "low"
) -> str:
    need = ", ".join(f'"{n}"' for n in needs)
    return (
        f'[[wp]]\nid = "{wid}"\ntitle = "Title {wid}"\nstage = 2\nneeds = [{need}]\n'
        f'owns = ["src/{wid.lower()}/"]\nsize = "{size}"\nrisk = "{risk}"\nlane = "any"\n'
        'ac = ["ok"]\n\n'
    )


def gate_toml(gid: str, needs: tuple[str, ...]) -> str:
    need = ", ".join(f'"{n}"' for n in needs)
    return (
        f'[[gate]]\nid = "{gid}"\ntitle = "Gate {gid}"\nkind = "checkpoint"\n'
        f"needs = [{need}]\n\n"
    )


# WP-01 -> WP-02, WP-03; WP-04 and WP-05 are free; G1 needs WP-01 and WP-02.
DEFAULT_WORK = (
    '[project]\nname = "Test"\nkey = "TST"\n\n'
    + wp_toml("WP-01")
    + wp_toml("WP-02", ("WP-01",))
    + wp_toml("WP-03", ("WP-01",), size="M")
    + wp_toml("WP-04")
    + wp_toml("WP-05", risk="high")
    + gate_toml("G1", ("WP-01", "WP-02"))
)


def make_project(
    root: Path, work: str | None = DEFAULT_WORK, lanes_max: int = 4, name: str = "Test"
) -> Path:
    (root / "melam.toml").write_text(
        f'[project]\nname = "{name}"\nkey = "TST"\n\n[lanes]\nmax = {lanes_max}\n',
        encoding="utf-8",
    )
    if work is not None:
        (root / "blueprint").mkdir(exist_ok=True)
        (root / "blueprint" / "work.toml").write_text(work, encoding="utf-8")
    return root


def write_events(root: Path, events: list[Event], extra_lines: tuple[str, ...] = ()) -> None:
    (root / ".melam").mkdir(exist_ok=True)
    lines = [json.dumps(asdict(e)) for e in events] + list(extra_lines)
    (root / ".melam" / "events.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
