"""Load `melam.toml` (contract K5): keys only, strict, no addresses."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from .model import BlueprintError, Settings
from .toml import read_toml
from .work import PROJECT_KEY

_ENUMS: dict[str, tuple[str, ...]] = {
    "project.mode": ("start", "adopt"),
    "ceremony.tier": ("lean", "course"),
    "lanes.default_model": ("haiku", "sonnet", "opus", "fable"),
    "lanes.executor": ("native", "projects", "scion"),
    "merge.mode": ("stream", "batch"),
}
_KEYS: dict[str, tuple[str, ...]] = {
    "project": ("name", "key", "mode"),
    "ceremony": ("tier",),
    "lanes": ("max", "default_model", "executor"),
    "merge": ("mode",),
    "mirrors": ("jira_project", "confluence_space", "artifact_url_file"),
    "guard": ("files",),
    "retro": ("generated_files",),
}
_ADDRESS_MARKS = ("://", "@", ".atlassian")


def _err(message: str) -> BlueprintError:
    return BlueprintError(f"melam.toml: {message}")


def _path_list(dotted: str, value: object) -> tuple[str, ...]:
    """A K5 array of repo-relative POSIX paths. `melam.guard` repeats these checks."""
    if not isinstance(value, list):
        raise _err(f"'{dotted}' must be an array of repo-relative paths")
    for entry in value:
        if not isinstance(entry, str) or not entry:
            raise _err(f"'{dotted}' entries must be non-empty strings")
        if "\\" in entry or entry.startswith("/") or re.match(r"^[A-Za-z]:", entry):
            raise _err(f"'{dotted}' entry '{entry}' must be relative, with / separators")
        if ".." in entry.split("/"):
            raise _err(f"'{dotted}' entry '{entry}' must not contain ..")
        if any(ch in entry for ch in "*?["):
            raise _err(f"'{dotted}' entry '{entry}' must not contain * ? [")
        if "://" in entry or "@" in entry:
            raise _err(f"'{dotted}' entry '{entry}' looks like an address")
    return tuple(value)


def load_settings(path: Path) -> Settings:
    data = read_toml(path)
    for table in sorted(set(data) - set(_KEYS)):
        raise _err(f"unknown table [{table}]")
    values: dict[str, Any] = {}
    for table, keys in _KEYS.items():
        body = data.get(table, {})
        if not isinstance(body, dict):
            raise _err(f"[{table}] must be a table")
        if table == "merge" and "auto" in body:
            raise _err("merge.auto does not exist; nothing merges automatically")
        for key in sorted(set(body) - set(keys)):
            raise _err(f"unknown key '{table}.{key}'")
        for key, value in body.items():
            dotted = f"{table}.{key}"
            if isinstance(value, str) and any(m in value for m in _ADDRESS_MARKS):
                raise _err(f"'{dotted}' looks like an address; addresses belong in .env")
            allowed = _ENUMS.get(dotted)
            if allowed is not None and value not in allowed:
                raise _err(f"'{dotted}' must be one of {', '.join(allowed)}")
            values[dotted] = value
    name, key = values.get("project.name"), values.get("project.key")
    if not isinstance(name, str) or not name:
        raise _err("'project.name' is required")
    if not isinstance(key, str) or not PROJECT_KEY.match(key):
        raise _err(f"'project.key' is required and must match {PROJECT_KEY.pattern}")
    lanes_max = values.get("lanes.max", 4)
    if isinstance(lanes_max, bool) or not isinstance(lanes_max, int) or not 1 <= lanes_max <= 8:
        raise _err("'lanes.max' must be a whole number from 1 to 8")
    for dotted in ("mirrors.jira_project", "mirrors.confluence_space", "mirrors.artifact_url_file"):
        if dotted in values and not isinstance(values[dotted], str):
            raise _err(f"'{dotted}' must be a string")
    guard_files = None
    if "guard.files" in values:
        guard_files = _path_list("guard.files", values["guard.files"])
    retro_files = _path_list("retro.generated_files", values.get("retro.generated_files", []))
    return Settings(
        name=name,
        key=key,
        mode=values.get("project.mode", "start"),
        tier=values.get("ceremony.tier", "lean"),
        lanes_max=lanes_max,
        default_model=values.get("lanes.default_model", "sonnet"),
        executor=values.get("lanes.executor", "native"),
        merge_mode=values.get("merge.mode", "stream"),
        jira_project=values.get("mirrors.jira_project", ""),
        confluence_space=values.get("mirrors.confluence_space", ""),
        artifact_url_file=values.get("mirrors.artifact_url_file", ""),
        guard_files=guard_files,
        retro_generated_files=retro_files,
    )
