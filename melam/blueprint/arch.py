"""Load `blueprint/architecture/architecture.toml` (contract K1) into immutable objects."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .model import (
    Architecture,
    BlueprintError,
    Edge,
    Environment,
    Flow,
    Node,
    Step,
    View,
)
from .toml import opt_str, read_toml, req_str, str_tuple

VIEWS = ("system", "platform")


def _list(table: dict[str, Any], key: str, where: str) -> list[dict[str, Any]]:
    value = table.get(key, [])
    if not isinstance(value, list) or not all(isinstance(v, dict) for v in value):
        raise BlueprintError(f"architecture.toml: {where}.{key} must be an array of tables")
    return value


def _number(table: dict[str, Any], key: str, where: str) -> float:
    value = table.get(key, 0)
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise BlueprintError(f"architecture.toml: {where}: '{key}' must be a number")
    return value


def _walk(value: Any, where: str, out: list[tuple[str, str]]) -> None:
    if isinstance(value, str):
        out.append((where, value))
    elif isinstance(value, dict):
        for k, v in value.items():
            _walk(v, f"{where}.{k}" if where else str(k), out)
    elif isinstance(value, list):
        for i, v in enumerate(value):
            _walk(v, f"{where}[{i}]", out)


def _node(raw: dict[str, Any], where: str) -> Node:
    nid = req_str(raw, "id", where)
    here = f"{where} node '{nid}'"
    return Node(
        id=nid,
        label=req_str(raw, "label", here),
        kind=req_str(raw, "kind", here),
        definition=req_str(raw, "definition", here),
        sub=opt_str(raw, "sub", here),
        col=_number(raw, "col", here),
        row=_number(raw, "row", here),
        owns=str_tuple(raw.get("owns"), f"{here}: owns"),
        provides=str_tuple(raw.get("provides"), f"{here}: provides"),
        uses=str_tuple(raw.get("uses"), f"{here}: uses"),
    )


def _edge(raw: dict[str, Any], where: str) -> Edge:
    return Edge(
        source=req_str(raw, "from", f"{where} edge"),
        target=req_str(raw, "to", f"{where} edge"),
        label=req_str(raw, "label", f"{where} edge"),
        kind=req_str(raw, "kind", f"{where} edge"),
    )


def _flow(raw: dict[str, Any]) -> Flow:
    fid = req_str(raw, "id", "devops flow")
    here = f"devops flow '{fid}'"
    lanes_raw = raw.get("lanes")
    if not isinstance(lanes_raw, list) or not all(
        isinstance(p, list) and len(p) == 2 and all(isinstance(s, str) for s in p)
        for p in lanes_raw
    ):
        raise BlueprintError(f"architecture.toml: {here}: 'lanes' must be a list of [id, label]")
    steps_raw = raw.get("steps")
    if not isinstance(steps_raw, list) or not all(isinstance(s, dict) for s in steps_raw):
        raise BlueprintError(f"architecture.toml: {here}: 'steps' must be a list of tables")
    steps = tuple(
        Step(
            source=req_str(s, "from", f"{here} step"),
            target=req_str(s, "to", f"{here} step"),
            kind=req_str(s, "kind", f"{here} step"),
            label=req_str(s, "label", f"{here} step"),
            note=opt_str(s, "note", f"{here} step"),
        )
        for s in steps_raw
    )
    return Flow(
        id=fid,
        title=req_str(raw, "title", here),
        trigger=req_str(raw, "trigger", here),
        outcome=req_str(raw, "outcome", here),
        lanes=tuple((str(p[0]), str(p[1])) for p in lanes_raw),
        steps=steps,
    )


def load_architecture(path: Path) -> Architecture:
    """Parse and shape-check `architecture.toml`; the K1 invariants are `check_architecture`'s."""
    data = read_toml(path)
    meta = data.get("meta")
    if not isinstance(meta, dict):
        raise BlueprintError("architecture.toml: [meta] table is required")
    views: dict[str, View] = {}
    for name in VIEWS:
        table = data.get(name, {})
        if not isinstance(table, dict):
            raise BlueprintError(f"architecture.toml: [{name}] must be a table")
        views[name] = View(
            nodes=tuple(_node(n, f"[{name}]") for n in _list(table, "node", name)),
            edges=tuple(_edge(e, f"[{name}]") for e in _list(table, "edge", name)),
        )
    devops = data.get("devops", {})
    if not isinstance(devops, dict):
        raise BlueprintError("architecture.toml: [devops] must be a table")
    flows = tuple(_flow(f) for f in _list(devops, "flow", "devops"))
    envs = tuple(
        Environment(
            id=req_str(e, "id", "devops environment"),
            name=req_str(e, "name", "devops environment"),
            where=req_str(e, "where", "devops environment"),
            runs=req_str(e, "runs", "devops environment"),
            gets=req_str(e, "gets", "devops environment"),
        )
        for e in _list(devops, "environment", "devops")
    )
    strings: list[tuple[str, str]] = []
    _walk(data, "", strings)
    return Architecture(
        project=req_str(meta, "project", "architecture.toml [meta]"),
        baseline=req_str(meta, "baseline", "architecture.toml [meta]"),
        views=views,
        flows=flows,
        environments=envs,
        strings=tuple(strings),
    )
