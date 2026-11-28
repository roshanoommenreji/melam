"""Load `blueprint/work.toml` (contract K1) into immutable objects."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, cast

from .model import BlueprintError, Gate, Project, Work, WorkPackage
from .toml import opt_str, read_toml, req_str, str_tuple

WP_ID = re.compile(r"^WP-\d{2,3}$")
GATE_ID = re.compile(r"^G\d+$")
PROJECT_KEY = re.compile(r"^[A-Z][A-Z0-9]{1,9}$")
COMPONENT = re.compile(r"^C\d{2}$")
GATE_KINDS = ("plan", "truth", "arch", "live", "prod", "checkpoint")
SIZES = ("S", "M", "L")
RISKS = ("low", "high")
LANES = ("subagent", "session", "main", "any")

_WP_KEYS = {"id", "title", "stage", "needs", "owns", "size", "risk", "lane", "component",
            "contracts", "goal", "tests", "ac", "status"}
_GATE_KEYS = {"id", "title", "kind", "needs", "owns", "size", "risk", "ac", "status"}
_GATE_FORBIDDEN = ("owns", "size", "risk", "ac", "status")
_TABLES = {"project", "wp", "gate"}
_ID_LINE = re.compile(r'^\s*id\s*=\s*"([^"]+)"')


def _tables(data: dict[str, Any], key: str) -> list[dict[str, Any]]:
    value = data.get(key, [])
    if not isinstance(value, list) or not all(isinstance(v, dict) for v in value):
        raise BlueprintError(f"work.toml: [[{key}]] must be an array of tables")
    return cast("list[dict[str, Any]]", value)


def _enum(table: dict[str, Any], key: str, allowed: tuple[str, ...], where: str) -> str:
    value = table.get(key)
    if value not in allowed:
        raise BlueprintError(f"{where}: '{key}' must be one of {', '.join(allowed)}")
    return str(value)


def load_work(path: Path) -> Work:
    """Parse and shape-check `work.toml`. Invariants across items are `check_work`'s job."""
    data = read_toml(path)
    warnings = [f"unknown table [{k}] in work.toml" for k in sorted(set(data) - _TABLES)]
    proj = data.get("project")
    if not isinstance(proj, dict):
        raise BlueprintError("work.toml: [project] table is required")
    key = req_str(proj, "key", "work.toml [project]")
    if not PROJECT_KEY.match(key):
        raise BlueprintError(f"work.toml [project]: key {key!r} must match {PROJECT_KEY.pattern}")
    project = Project(key=key, name=req_str(proj, "name", "work.toml [project]"))

    wps: list[WorkPackage] = []
    for n, raw in enumerate(_tables(data, "wp"), start=1):
        wid = raw.get("id")
        where = f"work.toml [[wp]] #{n}" + (f" {wid}" if isinstance(wid, str) else "")
        wid = req_str(raw, "id", where)
        if not WP_ID.match(wid):
            raise BlueprintError(f"{where}: id {wid!r} must match {WP_ID.pattern}")
        stage = raw.get("stage")
        if isinstance(stage, bool) or stage not in (1, 2, 3):
            raise BlueprintError(f"{where}: 'stage' must be 1, 2 or 3")
        component = opt_str(raw, "component", where)
        if component and not COMPONENT.match(component):
            raise BlueprintError(f"{where}: component {component!r} must match C<nn>")
        warnings += [f"{wid}: unknown key '{k}'" for k in sorted(set(raw) - _WP_KEYS)]
        wps.append(WorkPackage(
            id=wid,
            title=req_str(raw, "title", where),
            stage=int(stage),
            needs=str_tuple(raw.get("needs"), f"{where}: needs"),
            owns=str_tuple(raw.get("owns"), f"{where}: owns"),
            size=cast("Any", _enum(raw, "size", SIZES, where)),
            risk=cast("Any", _enum(raw, "risk", RISKS, where)),
            lane=_enum(raw, "lane", LANES, where),
            ac=str_tuple(raw.get("ac"), f"{where}: ac"),
            component=component,
            contracts=str_tuple(raw.get("contracts"), f"{where}: contracts"),
            goal=opt_str(raw, "goal", where),
            tests=str_tuple(raw.get("tests"), f"{where}: tests"),
            forbidden=("status",) if "status" in raw else (),
        ))

    gates: list[Gate] = []
    for n, raw in enumerate(_tables(data, "gate"), start=1):
        gid = raw.get("id")
        where = f"work.toml [[gate]] #{n}" + (f" {gid}" if isinstance(gid, str) else "")
        gid = req_str(raw, "id", where)
        if not GATE_ID.match(gid):
            raise BlueprintError(f"{where}: id {gid!r} must match {GATE_ID.pattern}")
        warnings += [f"{gid}: unknown key '{k}'" for k in sorted(set(raw) - _GATE_KEYS)]
        gates.append(Gate(
            id=gid,
            title=req_str(raw, "title", where),
            kind=_enum(raw, "kind", GATE_KINDS, where),
            needs=str_tuple(raw.get("needs"), f"{where}: needs"),
            forbidden=tuple(k for k in _GATE_FORBIDDEN if k in raw),
        ))
    return Work(project=project, gates=tuple(gates), wps=tuple(wps), warnings=tuple(warnings))


def line_index(path: Path) -> dict[str, int]:
    """Id to the 1-based line number of its `id = "..."` line (`tomllib` gives no lines)."""
    found: dict[str, int] = {}
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise BlueprintError(f"{path.name}: cannot read it ({exc.strerror})", code=2) from exc
    for number, line in enumerate(text.splitlines(), start=1):
        match = _ID_LINE.match(line)
        if match:
            found.setdefault(match.group(1), number)
    return found
