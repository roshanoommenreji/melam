"""Immutable objects for the blueprint files (contract K1) and the settings file (K5)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal


class BlueprintError(Exception):
    """A blueprint file cannot be loaded. `code` is the CLI exit code: 1 for a bad file, 2 when
    the file is missing or unreadable (an environment problem)."""

    def __init__(self, message: str, *, code: int = 1) -> None:
        super().__init__(message)
        self.message = message
        self.code = code


@dataclass(frozen=True, order=True)
class Problem:
    """One failed invariant. Sorted by (code, subject) so output is stable; prints as one line."""

    code: str
    subject: str
    message: str

    def __str__(self) -> str:
        return f"{self.code} {self.subject}: {self.message}"


@dataclass(frozen=True)
class Project:
    key: str
    name: str


@dataclass(frozen=True)
class WorkPackage:
    id: str
    title: str
    stage: int
    needs: tuple[str, ...]
    owns: tuple[str, ...]
    size: Literal["S", "M", "L"]
    risk: Literal["low", "high"]
    lane: str
    ac: tuple[str, ...]
    component: str = ""
    contracts: tuple[str, ...] = ()
    goal: str = ""
    tests: tuple[str, ...] = ()
    forbidden: tuple[str, ...] = ()  # keys that must not appear (K1 rule 9): `status`


@dataclass(frozen=True)
class Gate:
    id: str
    title: str
    kind: str
    needs: tuple[str, ...]
    forbidden: tuple[str, ...] = ()  # owns, size, risk, ac or status keys found (K1 rules 7, 9)


@dataclass(frozen=True)
class Work:
    project: Project
    gates: tuple[Gate, ...]
    wps: tuple[WorkPackage, ...]
    warnings: tuple[str, ...] = ()  # unknown keys: K1 is silent, so they are warnings

    def items(self) -> list[WorkPackage | Gate]:
        """Every WP, then every gate."""
        return [*self.wps, *self.gates]

    def item_ids(self) -> list[str]:
        """Every WP and gate id, in file order (duplicates kept so the check can report them)."""
        return [w.id for w in self.wps] + [g.id for g in self.gates]


@dataclass(frozen=True)
class Node:
    id: str
    label: str
    kind: str
    definition: str
    sub: str = ""
    col: float = 0
    row: float = 0
    owns: tuple[str, ...] = ()
    provides: tuple[str, ...] = ()
    uses: tuple[str, ...] = ()


@dataclass(frozen=True)
class Edge:
    source: str  # `from` in the file
    target: str  # `to` in the file
    label: str
    kind: str


@dataclass(frozen=True)
class View:
    nodes: tuple[Node, ...] = ()
    edges: tuple[Edge, ...] = ()


@dataclass(frozen=True)
class Step:
    source: str  # `from` in the file
    target: str  # `to` in the file
    kind: str
    label: str
    note: str = ""


@dataclass(frozen=True)
class Flow:
    id: str
    title: str
    trigger: str
    outcome: str
    lanes: tuple[tuple[str, str], ...]
    steps: tuple[Step, ...]


@dataclass(frozen=True)
class Environment:
    id: str
    name: str
    where: str
    runs: str
    gets: str


@dataclass(frozen=True)
class Architecture:
    project: str
    baseline: str
    views: dict[str, View]  # "system", "platform"
    flows: tuple[Flow, ...]
    environments: tuple[Environment, ...]
    strings: tuple[tuple[str, str], ...] = ()  # (location, text) of every string in the file


@dataclass(frozen=True)
class Settings:
    name: str
    key: str
    mode: str = "start"
    tier: str = "lean"
    lanes_max: int = 4
    default_model: str = "sonnet"
    executor: str = "native"
    merge_mode: str = "stream"
    jira_project: str = ""
    confluence_space: str = ""
    artifact_url_file: str = ""
    guard_files: tuple[str, ...] | None = None  # [guard].files; None = the built-in default
    retro_generated_files: tuple[str, ...] = ()  # [retro].generated_files: not hand edits
