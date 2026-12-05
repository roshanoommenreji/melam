"""The one `melam` command (C10, contract K6): parse, route, return an exit code.

This module holds no logic of its own beyond routing and output. Each command is handled by a
module's `run(args)`, imported only when its command is used. Importing this module reads no
`.env`, runs no git and opens no network connection (K5 rule 4).

Exit codes (K6): 0 ok, 1 a failed check or a refused action, 2 a usage or environment error.
"""

from __future__ import annotations

import argparse
import importlib
import os
import re
import sys
import traceback
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, NoReturn

from melam.blueprint.paths import find_project_root

__all__ = ["MelamError", "build_parser", "find_root", "main", "redact"]

_SECRET_VARS = ("JIRA_API_TOKEN", "JIRA_EMAIL", "JIRA_SITE_URL")


class MelamError(Exception):
    """An expected failure: one plain line (`message`) and an exit code (1 or 2)."""

    def __init__(self, message: str, code: int = 1) -> None:
        super().__init__(message)
        self.message = message
        self.code = code


def find_root(start: Path) -> Path:
    """The nearest folder upward holding `melam.toml` (or `blueprint/`)."""
    root = find_project_root(start)
    if root is None:
        raise MelamError(
            "not inside a Melam project (no melam.toml or blueprint/); cd to its root", 2
        )
    return root


def redact(text: str) -> str:
    """Replace the values of JIRA_API_TOKEN, JIRA_EMAIL and JIRA_SITE_URL, as a last guard."""
    for name in _SECRET_VARS:
        value = os.environ.get(name, "").strip()
        if value:
            text = text.replace(value, "<redacted>")
    return text


@dataclass(frozen=True)
class Route:
    """Where a command goes: `module.attr`, and who builds it if the module is missing."""

    module: str
    attr: str
    owner: str  # "WP-14" or "Stage 3": named in the "not built yet" line


class _Parser(argparse.ArgumentParser):
    """argparse with one plain line per usage error, exit 2 (K6), and no traceback."""

    def error(self, message: str) -> NoReturn:
        unknown = re.search(r"invalid choice: '([^']*)'", message)
        if self.prog == "melam" and unknown:
            line = f"melam: unknown command '{unknown.group(1)}'; try melam --help"
        else:
            line = f"{self.prog}: {message}; try {self.prog} --help"
        print(line, file=sys.stderr)
        raise SystemExit(2)


def build_parser() -> argparse.ArgumentParser:
    """One sub-parser per K6 command. The attribute names are the handlers' contract."""
    p = _Parser(prog="melam", description="Melam: architecture-first, parallel build system.")
    sub = p.add_subparsers(dest="command", metavar="<command>", required=True,
                           parser_class=_Parser)

    sub.add_parser("check", help="validate K1 and K5 invariants and lock consistency")

    plan = sub.add_parser("plan", help="waves, critical path, conflicts, ready set and ETA (K2)")
    plan.add_argument("--json", action="store_true", help="print the K2 result as JSON")
    plan.add_argument("--lanes", type=int, default=None,
                      help="lane count, 1-8 (default melam.toml)")
    plan.add_argument("--write", action="store_true", help="regenerate ROADMAP.md")

    event = sub.add_parser("event", help="append one K3 event")
    event.add_argument("id")
    event.add_argument("event")
    event.add_argument("--by", default="coordinator")
    event.add_argument("--ref", default="")
    event.add_argument("--note", default="")
    event.add_argument("--repo", default="", help="repo the event is about (kept in note)")
    event.add_argument("--events-dir", default=None, help="the coordinator's .melam folder")

    status = sub.add_parser("status", help="the folded state of every WP, gate and ACR")
    status.add_argument("--json", action="store_true")
    status.add_argument("--events-dir", default=None, help="the coordinator's .melam folder")

    brief = sub.add_parser("brief", help="resume brief; with --wp, that lane's brief (K4)")
    brief.add_argument("--wp", default=None, metavar="ID")

    lanes = sub.add_parser("lanes", help="select, report, card or order lanes")
    lanes.add_argument("lanes_command", choices=["select", "report", "card", "order"])
    lanes.add_argument("lanes_args", nargs=argparse.REMAINDER)

    inbox = sub.add_parser("inbox", help="everything waiting on Roshan, in merge order")
    inbox.add_argument("--json", action="store_true")

    arch = sub.add_parser("arch", help="baseline: status, lock or verify (passed to the guard)")
    arch.add_argument("arch_args", nargs=argparse.REMAINDER, metavar="status|lock|verify ...")

    acr = sub.add_parser("acr", help="architecture change requests")
    acr_sub = acr.add_subparsers(dest="acr_command", metavar="<action>", required=True,
                                 parser_class=_Parser)
    acr_new = acr_sub.add_parser("new", help="scaffold an ACR on a new acr/ branch")
    acr_new.add_argument("slug")
    acr_new.add_argument("--kind", choices=["minor", "major"], default="minor")

    sync = sub.add_parser("sync", help="mirror to Jira and Confluence (dry run by default)")
    sync.add_argument("--apply", action="store_true")
    sync.add_argument("--create-space", action="store_true", dest="create_space")
    sync.add_argument("--create-project", action="store_true", dest="create_project")

    graph = sub.add_parser("graph", help="knowledge graph (K7)")
    graph.add_argument("graph_command", choices=["build", "impact", "ready", "conflicts",
                                                 "coverage", "why", "drift"])
    graph.add_argument("node", nargs="?", default=None)
    graph.add_argument("--json", action="store_true")

    retro = sub.add_parser("retro", help="pilot metrics from the events")
    retro.add_argument("--json", action="store_true")
    retro.add_argument("--write", action="store_true")

    adopt = sub.add_parser("adopt", help="read-only discovery of an existing project")
    adopt.add_argument("--repo", default=None, metavar="PATH")
    return p


def _route(args: argparse.Namespace) -> Route:
    """The handler for a parsed command (the wiring table shared by every lane)."""
    c = args.command
    if c == "check":
        return Route("melam.blueprint.cli", "run", "WP-10")
    if c == "plan":
        return Route("melam.plan.cli", "run", "WP-10")
    if c == "event" and args.id == "import":  # `melam event import <file> --repo X`
        args.command, args.file = "import", args.event
        if not args.repo:
            raise MelamError("melam event import: --repo is required; try melam event --help", 2)
    if c in ("event", "status", "import") or args.command == "import":
        return Route("melam.events.cli", "run", "WP-13")
    if c == "retro":
        return Route("melam.retro.cli", "run", "WP-13")
    if c == "acr":
        return Route("melam.acr.cli", "run", "WP-11")
    if c == "sync":
        return Route("melam.mirrors.sync", "run", "WP-12")
    if c == "arch":
        return Route("melam.guard.__main__", "main", "WP-09")
    if c == "brief":
        if args.wp:
            return Route("melam.lanes.cli", "run_brief", "WP-14")
        return Route("melam.brief.build", "run", "WP-15")
    if c == "lanes":
        return Route("melam.lanes.cli", "run", "WP-14")
    if c == "inbox":
        return Route("melam.lanes.cli", "run_inbox", "WP-14")
    if c == "graph":
        return Route("melam.graph.cli", "run", "Stage 3")
    return Route("melam.adopt.cli", "run", "Stage 3")  # adopt


def _load(route: Route) -> Callable[..., int] | None:
    """The handler function, or None when its module is not built yet."""
    try:
        module = importlib.import_module(route.module)
    except ModuleNotFoundError as exc:
        missing = exc.name or ""
        if route.module == missing or route.module.startswith(missing + "."):
            return None
        raise
    handler: Callable[..., int] | None = getattr(module, route.attr, None)
    return handler


def _arch_argv(args: argparse.Namespace) -> list[str]:
    rest: list[str] = list(args.arch_args)
    if not rest or rest[0] not in ("status", "lock", "verify"):
        raise MelamError("melam arch: use status, lock or verify; try melam arch --help", 2)
    return rest


def _dispatch(args: argparse.Namespace) -> int:
    route = _route(args)
    handler = _load(route)
    if handler is None:
        print(f"melam {args.command}: not built yet ({route.owner})", file=sys.stderr)
        return 2
    if args.command == "arch":
        result: Any = handler(_arch_argv(args))
    else:
        args.root = find_root(Path.cwd())
        result = handler(args)
    return result if result in (0, 1, 2) else (0 if result is None else 1)


def _utf8() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
        except (AttributeError, ValueError, OSError):
            pass  # a captured or replaced stream: leave it alone


def _silence_stdout() -> None:
    """After a broken pipe, point stdout at the null device so exit does not flush into it."""
    try:
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
    except (OSError, ValueError, AttributeError):
        pass


def main(argv: list[str] | None = None) -> int:
    """Parse, dispatch, return the exit code. Never raises, never prints a traceback."""
    _utf8()
    try:
        args = build_parser().parse_args(argv)
    except SystemExit as exc:
        return exc.code if isinstance(exc.code, int) else (0 if exc.code is None else 2)
    try:
        return _dispatch(args)
    except BrokenPipeError:
        _silence_stdout()
        return 0
    except MelamError as exc:
        print(f"melam: {redact(exc.message)}", file=sys.stderr)
        return exc.code
    except KeyboardInterrupt:
        print("melam: interrupted", file=sys.stderr)
        return 2
    except Exception as exc:
        if os.environ.get("MELAM_DEBUG") == "1":
            traceback.print_exc()
        else:
            print(f"melam: internal error ({type(exc).__name__}); set MELAM_DEBUG=1 for details",
                  file=sys.stderr)
        return 2
