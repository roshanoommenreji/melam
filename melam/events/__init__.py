"""C04 events: the K3 log, its fold and `melam event` / `melam status`.

Everything else asks this package for events or folded state and never opens the file.
"""

from __future__ import annotations

from .fold import DONE_STATES, IdState, fold, state_map
from .log import ReadResult, append_event, read_events
from .model import Event, EventError, LockTimeout, make_event, validate_event
from .status import format_status

__all__ = [
    "DONE_STATES",
    "Event",
    "EventError",
    "IdState",
    "LockTimeout",
    "ReadResult",
    "append_event",
    "fold",
    "format_status",
    "make_event",
    "read_events",
    "state_map",
    "validate_event",
]
