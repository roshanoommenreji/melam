"""Parse a lane's one-line report and turn it into a K3 event (C05 behaviour 3, K4)."""

from __future__ import annotations

import re

from melam.events import Event, make_event
from melam.events.model import NOTE_MAX

from .model import STATUSES, Report, ReportError

_FIRST_LINE = re.compile(
    r"^(WP-\d{2,3}): (" + "|".join(STATUSES) + r") (?:—|--|-) (.{1,100})$"
)
_EXTRA = re.compile(r"^(pr|tests|acr|question):[ \t]*(.*?)[ \t]*$")
_USAGE = "first line must be: <WP-id>: <status> — <summary of 100 characters or fewer>"


def parse_report(message: str) -> Report:
    """Only the first line carries the status; later `key: value` lines fill `extras`."""
    lines = message.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    match = _FIRST_LINE.match(lines[0].strip())
    if match is None:
        raise ReportError(_USAGE)
    extras: dict[str, str] = {}
    for line in lines[1:]:
        found = _EXTRA.match(line.strip())
        if found and found.group(2):
            extras.setdefault(found.group(1), found.group(2))
    return Report(match.group(1), match.group(2), match.group(3), extras)


def _cap(note: str) -> str:
    return note[:NOTE_MAX]


def report_to_event(r: Report, current_state: str) -> Event | None:
    """The K3 event a report stands for, or None when it must not change anything.

    A lane's `done` counts only once Roshan merged the PR, so it maps to an event only when the
    folded state is already `merged`.
    """
    by = f"lane:{r.wp_id.lower()}"
    if r.status == "started":
        return make_event(r.wp_id, "started", by=by, note=_cap(r.summary))
    if r.status == "pr-open":
        ref = r.extras.get("pr", "")
        if ref and not ref.startswith("#"):
            ref = "#" + ref
        note = r.extras.get("tests") or r.summary
        return make_event(r.wp_id, "pr_opened", by=by, ref=ref, note=_cap(note))
    if r.status == "blocked":
        note = r.extras.get("question") or r.summary
        return make_event(r.wp_id, "blocked", by=by, note=_cap(note))
    if r.status == "needs-input":
        text = r.extras.get("question") or r.summary
        return make_event(r.wp_id, "blocked", by=by, note=_cap(f"needs-input: {text}"))
    if r.status == "failed":
        return make_event(r.wp_id, "blocked", by=by, note=_cap(f"failed: {r.summary}"))
    if current_state == "merged":
        return make_event(r.wp_id, "done", by=by, note=_cap(r.summary))
    return None
