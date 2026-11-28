"""The K2 plan result as immutable objects."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


class PlanError(Exception):
    """A cycle, a duplicate id or a missing id: the plan cannot be computed."""


@dataclass(frozen=True)
class Wave:
    index: int
    items: tuple[str, ...]


@dataclass(frozen=True)
class Conflict:
    wave: int
    a: str
    b: str
    path: str


@dataclass(frozen=True)
class Eta:
    lanes_max: int
    hours_per_size: dict[str, int]
    wave_hours: tuple[int, ...]
    total_hours: int


@dataclass(frozen=True)
class Plan:
    waves: tuple[Wave, ...]
    critical_path: tuple[str, ...]
    width: int
    conflicts: tuple[Conflict, ...]
    ready: tuple[str, ...]
    eta: Eta

    def to_dict(self) -> dict[str, Any]:
        """Exactly the K2 keys, as plain JSON types."""
        return {
            "version": 1,
            "waves": [{"index": w.index, "items": list(w.items)} for w in self.waves],
            "critical_path": list(self.critical_path),
            "width": self.width,
            "conflicts": [
                {"wave": c.wave, "a": c.a, "b": c.b, "path": c.path} for c in self.conflicts
            ],
            "ready": list(self.ready),
            "eta": {
                "lanes_max": self.eta.lanes_max,
                "hours_per_size": dict(self.eta.hours_per_size),
                "wave_hours": list(self.eta.wave_hours),
                "total_hours": self.eta.total_hours,
            },
        }
