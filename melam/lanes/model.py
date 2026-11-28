"""Plain data and errors for C05. No behaviour lives here."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

STATUSES = ("started", "pr-open", "blocked", "needs-input", "done", "failed")
REQUIRED_CHECKS = ("lint", "types", "tests", "gitleaks", "arch-verify")


class LanesError(Exception):
    """An expected failure: one plain line. `code` is the CLI exit code (1 refused, 2 usage)."""

    code = 1


class BriefError(LanesError):
    """A brief that is too long, or names a contract file that is not there."""


class ReportError(LanesError):
    """A report line that does not follow K4."""


class NotAvailable(LanesError):
    """An executor that Melam cannot drive yet."""

    code = 2


class GhError(LanesError):
    """`gh` is missing, not logged in, slow, or answered something unreadable."""

    code = 2


@dataclass(frozen=True)
class Report:
    wp_id: str
    status: str
    summary: str
    extras: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class PrInfo:
    """What a merge card needs to know about one pull request."""

    number: int
    title: str
    body: str
    branch: str
    files: tuple[str, ...] = ()
    checks: Mapping[str, str] = field(default_factory=dict)  # name -> success|failure|pending
    url: str = ""
    state: str = "OPEN"
    draft: bool = False

    @property
    def is_acr(self) -> bool:
        return self.branch.lower().startswith("acr/")


@dataclass(frozen=True)
class OrderedPr:
    id: str
    position: int  # 1-based
    reason: str


@dataclass(frozen=True)
class CardContext:
    """Everything a card needs besides the PR and the WP."""

    open_prs: tuple[PrInfo, ...] = ()
    order: tuple[OrderedPr, ...] = ()
    graph: Mapping[str, Any] | None = None  # parsed .melam/graph.json (K7), when it exists


@dataclass(frozen=True)
class LaunchPlan:
    """Data the coordinator runs: C05 itself starts nothing."""

    executor: str
    wp_id: str
    branch: str
    cwd: str  # the worktree, as a POSIX path
    argv: list[str]  # the launch command; empty when a person pastes the prompt
    prompt: str
    setup: list[list[str]] = field(default_factory=list)  # commands that make the worktree
    agent_spec: dict[str, Any] = field(default_factory=dict)  # the same launch as an Agent call


@dataclass(frozen=True)
class InboxItem:
    kind: str  # acr | gate | pr | question
    id: str
    title: str = ""
    ref: str = ""
    detail: str = ""
    red: bool = False
