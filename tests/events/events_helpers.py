"""Helpers for the events tests."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from melam.events import Event

IST = timezone(timedelta(hours=5, minutes=30))


def ev(
    id: str,
    event: str,
    *,
    by: str = "coordinator",
    ref: str = "",
    note: str = "",
    ts: str = "2026-11-28T13:00:00+05:30",
) -> Event:
    return Event(ts=ts, id=id, event=event, by=by, ref=ref, note=note)


def at(hour: int, minute: int = 0, second: int = 0) -> datetime:
    return datetime(2026, 11, 28, hour, minute, second, tzinfo=IST)
