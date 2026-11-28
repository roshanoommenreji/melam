"""`melam status`: the folded state of every WP, gate and ACR, as text or JSON."""

from __future__ import annotations

import json
import re
import tomllib
from collections.abc import Iterable, Mapping
from dataclasses import asdict
from pathlib import Path
from typing import Any

from .fold import IdState

_HEAD = ("ID", "STATE", "SINCE", "REF", "NOTE")
_ACR_FILE = re.compile(r"^(ACR-\d{3})-.*\.md$")
_NATURAL = re.compile(r"^([A-Za-z]+)-?(\d+)$")


def _sort_key(id: str) -> tuple[str, int, str]:
    m = _NATURAL.match(id)
    return (m.group(1), int(m.group(2)), id) if m else (id, 0, id)


def _row(id: str, s: IdState | None) -> dict[str, Any]:
    if s is None:
        return {"id": id, "state": "todo", "since": "", "by": "", "ref": "", "note": "", "pr": ""}
    return {"id": id, **asdict(s)}


def format_status(
    folded: Mapping[str, IdState], ids: Iterable[str], skipped: int, as_json: bool
) -> str:
    """Every id passed in and every id in the fold, sorted. Deterministic given the log."""
    names = sorted(set(ids) | set(folded), key=_sort_key)
    rows = [_row(i, folded.get(i)) for i in names]
    if as_json:
        return json.dumps({"items": rows, "skipped": skipped, "version": 1}, indent=2,
                          sort_keys=True)
    table = [list(_HEAD)] + [
        [r["id"], r["state"], r["since"] or "-", r["ref"] or r["pr"] or "-", r["note"]]
        for r in rows
    ]
    widths = [max(len(row[c]) for row in table) for c in range(4)]
    lines = [
        "  ".join(cell.ljust(widths[c]) for c, cell in enumerate(row[:4])) + "  " + row[4]
        for row in table
    ]
    out = [ln.rstrip() for ln in lines]
    if skipped:
        out.append(f"skipped {skipped} malformed line(s)")
    return "\n".join(out)


def known_ids(root: Path) -> list[str]:
    """Ids the project knows: WPs and gates from work.toml, ACRs from blueprint/changes."""
    ids: list[str] = []
    try:
        data = tomllib.loads((root / "blueprint" / "work.toml").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    for kind in ("wp", "gate"):
        for item in data.get(kind, []):
            if isinstance(item, dict) and isinstance(item.get("id"), str):
                ids.append(item["id"])
    try:
        names = [p.name for p in (root / "blueprint" / "changes").iterdir()]
    except OSError:
        names = []
    for name in names:
        m = _ACR_FILE.match(name)
        if m:
            ids.append(m.group(1))
    return sorted(set(ids), key=_sort_key)
