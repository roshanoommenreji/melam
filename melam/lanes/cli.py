"""`melam brief --wp`, `melam lanes ...` and `melam inbox` (K6), and `python -m melam.lanes`.

Handlers return exit codes: 0 ok, 1 a check failed or an action was refused, 2 a usage or
environment error. An expected failure prints one plain line and never a traceback.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, NoReturn

from melam.blueprint.arch import load_architecture
from melam.blueprint.model import BlueprintError, Work, WorkPackage
from melam.blueprint.paths import contract_ids, find_project_root
from melam.blueprint.settings import load_settings
from melam.blueprint.work import load_work
from melam.events import DONE_STATES, EventError, IdState, fold, read_events, validate_event
from melam.plan import PlanError, compute_plan

from . import gh, inflight
from .brief import branch_name, build_brief, write_brief
from .card import build_card
from .inbox import build_inbox, format_inbox
from .inflight import InFlightError
from .model import CardContext, GhError, LanesError, PrInfo
from .order import merge_order
from .report import parse_report, report_to_event
from .select import select_lanes

COMMANDS = ("select", "brief", "report", "card", "order", "inbox")
_WP_BRANCH = re.compile(r"^wp/(WP-\d{2,3})(?:-|$)")


def _fail(message: str, code: int) -> int:
    print(f"melam lanes: {message}", file=sys.stderr)
    return code


class _Parser(argparse.ArgumentParser):
    """One plain line per usage error, exit 2 (K6)."""

    def error(self, message: str) -> NoReturn:
        print(f"{self.prog}: {message}", file=sys.stderr)
        raise SystemExit(2)


@dataclass
class _World:
    root: Path
    work: Work
    folded: dict[str, IdState]
    lanes_max: int
    skipped: int

    @property
    def states(self) -> dict[str, str]:
        return {i: s.state for i, s in self.folded.items()}

    def plan(self) -> dict[str, Any]:
        return compute_plan(
            self.work, contract_ids(self.root), self.states, lanes_max=self.lanes_max
        ).to_dict()

    def wp(self, wp_id: str) -> WorkPackage | None:
        return next((w for w in self.work.wps if w.id == wp_id), None)


def _root(args: argparse.Namespace) -> Path:
    root: Path | None = getattr(args, "root", None) or find_project_root(Path.cwd())
    if root is None:
        raise LanesError("not inside a Melam project (no melam.toml or blueprint/); cd to its root")
    return root


def _load(args: argparse.Namespace) -> _World:
    root = _root(args)
    try:
        work = load_work(root / "blueprint" / "work.toml")
        settings = root / "melam.toml"
        lanes_max = load_settings(settings).lanes_max if settings.is_file() else 4
        res = read_events(root / ".melam" / "events.jsonl")
    except BlueprintError as exc:
        raise _Exit(exc.message, exc.code) from exc
    except EventError as exc:
        raise _Exit(str(exc), 2) from exc
    return _World(root, work, fold(res.events), lanes_max, res.skipped)


class _Exit(Exception):
    def __init__(self, message: str, code: int) -> None:
        super().__init__(message)
        self.message, self.code = message, code


def _guarded(args: argparse.Namespace, action: Any) -> int:
    """Run `action(args)`; turn the expected failures into one line and an exit code."""
    try:
        return int(action(args))
    except _Exit as exc:
        return _fail(exc.message, exc.code)
    except LanesError as exc:
        return _fail(str(exc), exc.code)
    except PlanError as exc:
        return _fail(str(exc), 1)


# ── melam brief --wp ──────────────────────────────────────────────────────────────────────────


def _brief(args: argparse.Namespace) -> int:
    world = _load(args)
    wp = world.wp(args.wp)
    if wp is None:
        raise _Exit(f"unknown work package {args.wp!r}; see blueprint/work.toml", 2)
    try:
        arch = load_architecture(world.root / "blueprint" / "architecture" / "architecture.toml")
    except BlueprintError as exc:
        raise _Exit(exc.message, exc.code) from exc
    try:
        if (world.root / ".git").exists():  # a folder that is not a repo has nothing in flight
            inflight.check(world.root, [wp.id], own_branch=branch_name(wp))
    except InFlightError as exc:
        raise _Exit(exc.message, exc.code) from exc
    text = build_brief(wp, world.work, arch, world.root, "")
    path = write_brief(world.root, wp.id, text)
    print(f"wrote {path.relative_to(world.root).as_posix()} ({len(text.splitlines())} lines)")
    return 0


def run_brief(args: argparse.Namespace) -> int:
    """`melam brief --wp ID`: write that lane's K4 brief to `.melam/briefs/<WP-id>.md`."""
    return _guarded(args, _brief)


# ── melam lanes select ────────────────────────────────────────────────────────────────────────


def _select(world: _World, rest: list[str]) -> int:
    p = _Parser("melam lanes select")
    p.add_argument("--lanes", type=int, default=None)
    p.add_argument("--json", action="store_true")
    opts = p.parse_args(rest)
    lanes = world.lanes_max if opts.lanes is None else opts.lanes
    if not 1 <= lanes <= 8:
        raise _Exit(f"--lanes must be from 1 to 8, not {lanes}", 2)
    world.lanes_max = lanes
    chosen = select_lanes(world.plan(), world.work, world.states, lanes)
    if opts.json:
        print(json.dumps({"lanes_max": lanes, "select": chosen}, indent=2))
    elif chosen:
        print("\n".join(chosen))
    else:
        print("no lane can start now (no free lane, or nothing ready that fits)")
    return 0


# ── melam lanes report ────────────────────────────────────────────────────────────────────────


def _report(world: _World, rest: list[str]) -> int:
    p = _Parser("melam lanes report")
    p.add_argument("text", nargs="*", help="the report lines; with none, read standard input")
    opts = p.parse_args(rest)
    message = "\n".join(opts.text) if opts.text else sys.stdin.read()
    r = parse_report(message)
    if world.wp(r.wp_id) is None:
        raise _Exit(f"unknown work package {r.wp_id!r}; see blueprint/work.toml", 2)
    state = world.states.get(r.wp_id, "todo")
    event = report_to_event(r, state)
    if event is None:
        print(f"no event: a lane's done counts only after the merge ({r.wp_id} is {state})")
        return 0
    problems = validate_event(event)
    if problems:
        raise _Exit("; ".join(problems), 1)
    print("would append: " + json.dumps(asdict(event), ensure_ascii=False))
    cmd = f"melam event {event.id} {event.event} --by {event.by}"
    if event.ref:
        cmd += f" --ref '{event.ref}'"
    if event.note:
        cmd += ' --note "' + event.note.replace('"', "").replace("'", "") + '"'
    print(f"record it with: {cmd}")
    return 0


# ── melam lanes order ─────────────────────────────────────────────────────────────────────────


def _open_wps(world: _World, extra: tuple[str, ...] = ()) -> list[WorkPackage]:
    ids = {i for i, s in world.folded.items() if s.state == "review"} | set(extra)
    return [w for w in world.work.wps if w.id in ids]


def _order(world: _World, rest: list[str]) -> int:
    p = _Parser("melam lanes order")
    p.add_argument("--json", action="store_true")
    opts = p.parse_args(rest)
    done = {i for i, s in world.folded.items() if s.state in DONE_STATES}
    order = merge_order(_open_wps(world), done)
    refs = {o.id: world.folded[o.id].pr or world.folded[o.id].ref for o in order}
    if opts.json:
        rows = [{**asdict(o), "ref": refs[o.id]} for o in order]
        print(json.dumps({"order": rows}, indent=2))
    elif not order:
        print("no PRs are waiting for a merge")
    else:
        for o in order:
            ref = f" ({refs[o.id]})" if refs[o.id] else ""
            print(f"{o.position}. {o.id}{ref}: {o.reason}")
    return 0


# ── melam lanes card ──────────────────────────────────────────────────────────────────────────


def _graph(root: Path) -> dict[str, Any] | None:
    try:
        data = json.loads((root / ".melam" / "graph.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _wp_of_branch(branch: str) -> str:
    """`WP-14` from `wp/WP-14-lanes`, else an empty string."""
    m = _WP_BRANCH.match(branch)
    return m.group(1) if m else ""


def _card(world: _World, rest: list[str]) -> int:
    p = _Parser("melam lanes card")
    p.add_argument("pr", help="the PR number")
    p.add_argument("--post", action="store_true", help="post the card as a PR comment")
    opts = p.parse_args(rest)
    try:
        number = int(opts.pr.lstrip("#"))
    except ValueError:
        raise _Exit(f"PR number must be a number, not {opts.pr!r}", 2) from None
    this = gh.pr_info(number)
    wp: WorkPackage | None = None
    if not this.is_acr:
        wp_id = _wp_of_branch(this.branch)
        if not wp_id:
            raise _Exit(
                f"cannot tell which WP PR #{number} is for; its branch must be "
                f"wp/<WP-id>-<slug> or acr/ACR-<nnn>-<slug>, not {this.branch!r}", 2)
        wp = world.wp(wp_id)
        if wp is None:
            raise _Exit(f"PR #{number} names {wp_id}, which is not in blueprint/work.toml", 2)
    try:
        others = gh.open_prs()
    except GhError as exc:
        print(f"melam lanes: conflicts not checked ({exc})", file=sys.stderr)
        others = []
    open_prs = tuple([this, *(o for o in others if o.number != number)])
    extra = tuple(_branch_wps(open_prs)) + ((wp.id,) if wp else ())
    done = {i for i, s in world.folded.items() if s.state in DONE_STATES}
    order = tuple(merge_order(_open_wps(world, extra), done))
    ctx = CardContext(open_prs=open_prs, order=order, graph=_graph(world.root))
    text = build_card(wp, this, world.work, world.plan(), ctx)
    print(text)
    if opts.post:
        gh.post_comment(number, text)
        print(f"posted the card to PR #{number}")
    return 0


def _branch_wps(prs: tuple[PrInfo, ...]) -> list[str]:
    return [w for w in (_wp_of_branch(p.branch) for p in prs) if w]


_SUBCOMMANDS = {"select": _select, "report": _report, "order": _order, "card": _card}


def _lanes(args: argparse.Namespace) -> int:
    world = _load(args)
    handler = _SUBCOMMANDS[args.lanes_command]
    return int(handler(world, list(args.lanes_args)))


def run(args: argparse.Namespace) -> int:
    """`melam lanes select|report|card|order`: `args.lanes_command` and `args.lanes_args`."""
    try:
        return _guarded(args, _lanes)
    except SystemExit as stop:  # a usage error: the parser printed its one line
        return stop.code if isinstance(stop.code, int) else 2


# ── melam inbox ───────────────────────────────────────────────────────────────────────────────


def _inbox(args: argparse.Namespace) -> int:
    world = _load(args)
    prs: list[PrInfo] | None = None
    note = ""
    if not gh.available():
        note = "gh not available; listed from events only"
    else:
        try:
            prs = gh.open_prs()
        except GhError as exc:
            note = f"{exc}; listed from events only"
    items = build_inbox(world.work, world.plan(), world.folded, prs)
    if world.skipped:
        note = (note + "; " if note else "") + f"skipped {world.skipped} malformed event lines"
    if args.json:
        print(json.dumps({"note": note, "items": [asdict(i) for i in items]}, indent=2))
    else:
        print(format_inbox(items, note))
    return 0


def run_inbox(args: argparse.Namespace) -> int:
    """`melam inbox [--json]`: what waits on Roshan, in merge order."""
    return _guarded(args, _inbox)


# ── python -m melam.lanes ─────────────────────────────────────────────────────────────────────


def main(argv: list[str] | None = None) -> int:
    """`python -m melam.lanes <select|brief|report|card|order|inbox> ...`."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
        except (AttributeError, ValueError, OSError):
            pass
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] not in COMMANDS:
        print(f"usage: python -m melam.lanes <{'|'.join(COMMANDS)}> ...", file=sys.stderr)
        return 2
    command, rest = args[0], args[1:]
    try:
        if command in ("brief", "inbox"):
            p = _Parser(f"melam lanes {command}")
            if command == "brief":
                p.add_argument("--wp", required=True, metavar="ID")
            else:
                p.add_argument("--json", action="store_true")
            ns = p.parse_args(rest)
            ns.root = None
            return run_brief(ns) if command == "brief" else run_inbox(ns)
        return run(argparse.Namespace(root=None, command="lanes", lanes_command=command,
                                      lanes_args=rest))
    except SystemExit as stop:
        return stop.code if isinstance(stop.code, int) else 2
