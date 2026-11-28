"""Builders for the lanes tests. Nothing here touches the repo's own .melam or runs gh."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

from melam.blueprint.model import (
    Architecture,
    Gate,
    Node,
    Project,
    View,
    Work,
    WorkPackage,
)
from melam.events import Event
from melam.lanes.model import PrInfo

REPO = Path(__file__).resolve().parents[2]


def wp(
    id: str,
    *,
    title: str = "Some work",
    needs: tuple[str, ...] = (),
    owns: tuple[str, ...] | None = None,
    size: str = "S",
    risk: str = "low",
    component: str = "",
    contracts: tuple[str, ...] = (),
    ac: tuple[str, ...] = ("first criterion", "second criterion"),
    tests: tuple[str, ...] = (),
    goal: str = "",
) -> WorkPackage:
    return WorkPackage(
        id=id, title=title, stage=2, needs=needs,
        owns=owns if owns is not None else (f"melam/{id.lower()}/", f"tests/{id.lower()}/"),
        size=size,  # type: ignore[arg-type]
        risk=risk,  # type: ignore[arg-type]
        lane="session", ac=ac, component=component, contracts=contracts, goal=goal, tests=tests,
    )


def gate(id: str, needs: tuple[str, ...] = ()) -> Gate:
    return Gate(id=id, title=f"Gate {id}", kind="checkpoint", needs=needs)


def work_of(*wps: WorkPackage, gates: tuple[Gate, ...] = ()) -> Work:
    return Work(project=Project(key="MELAM", name="Melam"), gates=gates, wps=tuple(wps))


def arch_with(component: str = "C05", definition: str = "Does the lane things.") -> Architecture:
    node = Node(id="c05-lanes", label="lanes", kind="component", definition=definition,
                sub=component)
    return Architecture(project="melam", baseline="ARCH-1.0",
                        views={"system": View(nodes=(node,)), "platform": View()},
                        flows=(), environments=())


def ev(id: str, event: str, *, by: str = "coordinator", ref: str = "", note: str = "",
       ts: str = "2026-11-28T13:00:00+05:30") -> Event:
    return Event(ts=ts, id=id, event=event, by=by, ref=ref, note=note)


def pr(number: int, branch: str, *, files: tuple[str, ...] = (), body: str = "",
       checks: dict[str, str] | None = None, title: str = "A PR") -> PrInfo:
    return PrInfo(number=number, title=title, body=body, branch=branch, files=files,
                  checks=checks or {})


def make_project(dest: Path) -> Path:
    """Copy the real blueprint and melam.toml into `dest`; create an empty .melam/."""
    dest.mkdir(parents=True)
    shutil.copytree(REPO / "blueprint", dest / "blueprint")
    shutil.copy(REPO / "melam.toml", dest / "melam.toml")
    (dest / ".melam").mkdir()
    return dest


def write_events(root: Path, events: list[Event]) -> Path:
    path = root / ".melam" / "events.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [json.dumps(e.__dict__, ensure_ascii=False) for e in events]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def plan_dict(ready: list[str], critical: list[str] | None = None) -> dict[str, Any]:
    return {"version": 1, "ready": ready, "critical_path": critical or []}
