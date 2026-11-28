"""Small helpers shared by the loaders: read a TOML file and fail with one plain message."""

from __future__ import annotations

import tomllib
from pathlib import Path
from typing import Any

from .model import BlueprintError


def read_toml(path: Path) -> dict[str, Any]:
    """Read bytes, decode UTF-8, parse. A missing file is an environment error (code 2)."""
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise BlueprintError(
            f"{path.name}: cannot read {path.as_posix()} ({exc.strerror or 'error'}); "
            "run from the project root",
            code=2,
        ) from exc
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise BlueprintError(f"{path.name}: not UTF-8; save the file as UTF-8", code=2) from exc
    try:
        return tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        raise BlueprintError(f"{path.name}: invalid TOML ({exc})") from exc


def str_tuple(value: Any, where: str) -> tuple[str, ...]:
    if value is None:
        return ()
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise BlueprintError(f"{where} must be a list of strings")
    return tuple(value)


def req_str(table: dict[str, Any], key: str, where: str) -> str:
    value = table.get(key)
    if not isinstance(value, str) or not value:
        raise BlueprintError(f"{where}: '{key}' is required and must be a non-empty string")
    return value


def opt_str(table: dict[str, Any], key: str, where: str) -> str:
    value = table.get(key, "")
    if not isinstance(value, str):
        raise BlueprintError(f"{where}: '{key}' must be a string")
    return value
