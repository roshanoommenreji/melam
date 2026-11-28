"""Fold `.melam/events.jsonl` into a state per id (K3 fold rules), for `ready` and the ROADMAP.

The event writer and the full fold belong to C04 (WP-13). This reads the same file, with the same
rules, so the plan can show states before that lands.
"""

from __future__ import annotations

import json
from pathlib import Path

STATE_OF = {
    "started": "running", "unblocked": "running", "pr_opened": "review", "blocked": "blocked",
    "merged": "merged", "done": "done", "dropped": "dropped", "gate_passed": "passed",
    "acr_opened": "open", "acr_merged": "approved", "acr_closed": "rejected",
}


def read_states(root: Path) -> tuple[dict[str, str], int]:
    """The state of every id with an event, and how many malformed lines were skipped.

    `ready` sets no state. A missing file means no events, so every id is `todo`.
    """
    path = root / ".melam" / "events.jsonl"
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return {}, 0
    states: dict[str, str] = {}
    skipped = 0
    for line in text.splitlines():
        if not line.strip():
            continue
        try:
            event = json.loads(line)
            ident, name = event["id"], event["event"]
            if not isinstance(ident, str) or not isinstance(name, str):
                raise TypeError("id and event must be strings")
        except (json.JSONDecodeError, KeyError, TypeError):
            skipped += 1
            continue
        if name in STATE_OF:
            states[ident] = STATE_OF[name]
    return states, skipped
