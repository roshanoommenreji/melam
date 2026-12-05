"""K3 event model: the dataclass, the vocabulary and validation (on append only)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any

EVENT_NAMES = (
    "ready",
    "started",
    "pr_opened",
    "blocked",
    "unblocked",
    "merged",
    "done",
    "dropped",
    "gate_passed",
    "acr_opened",
    "acr_merged",
    "acr_closed",
)
FIELDS = ("ts", "id", "event", "by", "ref", "note")
ACR_EVENTS = ("acr_opened", "acr_merged", "acr_closed")
NOTE_MAX = 200

WP_ID = re.compile(r"^WP-\d{2,3}$")
GATE_ID = re.compile(r"^G\d+$")
ACR_ID = re.compile(r"^ACR-\d{3}$")
_BY = re.compile(r"^(lane:[a-z0-9-]+|coordinator|roshan|melam)$")
_REF = re.compile(r"^(#\d+|ACR-\d{3}|[0-9a-fA-F]{7,40})?$")
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")
_NOTE_BANNED = ("://", "@", ".atlassian", "ATATT", "ghp_")
_TWELVE_DIGITS = re.compile(r"\d{12}")


class EventError(Exception):
    """A problem with an event or the log (the CLI turns it into one line)."""


class LockTimeout(EventError):
    """`.melam/events.lock` could not be taken in time."""


@dataclass(frozen=True)
class Event:
    """One K3 line. The field order is the JSON key order."""

    ts: str
    id: str
    event: str
    by: str
    ref: str
    note: str


def make_event(
    id: str,
    event: str,
    *,
    by: str = "coordinator",
    ref: str = "",
    note: str = "",
    now: datetime | None = None,
) -> Event:
    """Stamp `ts` with local time and its UTC offset, to the second."""
    moment = now if now is not None else datetime.now().astimezone()
    if moment.tzinfo is None:
        moment = moment.astimezone()
    return Event(moment.replace(microsecond=0).isoformat(), id, event, by, ref, note)


def id_kind(id: str) -> str | None:
    """`wp`, `gate`, `acr`, or None for anything else."""
    if WP_ID.match(id):
        return "wp"
    if GATE_ID.match(id):
        return "gate"
    if ACR_ID.match(id):
        return "acr"
    return None


def parse_ts(ts: str) -> datetime | None:
    """A timezone-aware datetime, or None when `ts` is not ISO 8601 with an offset."""
    try:
        moment = datetime.fromisoformat(ts)
    except ValueError:
        return None
    return moment if moment.tzinfo is not None else None


def validate_event(e: Event) -> list[str]:
    """Reasons the event is invalid; empty means valid."""
    out: list[str] = []
    if parse_ts(e.ts) is None:
        out.append(f"ts {e.ts!r} is not ISO 8601 with a UTC offset")
    kind = id_kind(e.id)
    if kind is None:
        out.append(f"id {e.id!r} must look like WP-07, G1 or ACR-003")
    if e.event not in EVENT_NAMES:
        out.append(f"event {e.event!r} is not one of: {', '.join(EVENT_NAMES)}")
    elif kind is not None:
        want = "gate" if e.event == "gate_passed" else "acr" if e.event in ACR_EVENTS else "wp"
        if kind != want:
            out.append(f"event {e.event} is only for {want.upper()} ids, not {e.id}")
    if not _BY.match(e.by):
        out.append(f"by {e.by!r} must be lane:<name>, coordinator, roshan or melam")
    if not _REF.match(e.ref):
        out.append(f"ref {e.ref!r} must be #<pr>, ACR-<nnn>, a 7-40 hex sha, or empty")
    out += _note_problems(e.note)
    return out


def _note_problems(note: str) -> list[str]:
    if len(note) > NOTE_MAX:
        return [f"note is {len(note)} characters; the limit is {NOTE_MAX}"]
    if _CONTROL.search(note):
        return ["note must not contain control characters"]
    if any(bad in note for bad in _NOTE_BANNED) or _TWELVE_DIGITS.search(note):
        return ["note must not contain a URL, hostname, email, account id or token"]
    return []


def event_from_obj(obj: Any) -> Event | None:
    """Reader side: an Event if `obj` has every K3 field as a string and a known event."""
    if not isinstance(obj, dict) or any(not isinstance(obj.get(k), str) for k in FIELDS):
        return None
    if obj["event"] not in EVENT_NAMES:
        return None
    return Event(*(obj[k] for k in FIELDS))


REPO_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,39}$")
_REPO_TAG = re.compile(r"^\[repo:([A-Za-z0-9][A-Za-z0-9._-]{0,39})\] ?")


def tag_repo(note: str, repo: str) -> str:
    """K3 has no repo field, so the repo rides in `note` as a leading `[repo:<name>] `."""
    if not REPO_NAME.match(repo):
        raise EventError(f"--repo {repo!r} must be a short name: letters, digits, . _ -")
    return f"[repo:{repo}] {note}".rstrip()


def repo_of(e: Event) -> str:
    """The repo an event was recorded for, or "" when it has no tag."""
    m = _REPO_TAG.match(e.note)
    return m.group(1) if m else ""
