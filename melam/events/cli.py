"""`melam event` and `melam status` (K6). Expected failures: one plain line, exit 1 or 2."""

from __future__ import annotations

import argparse
import io
import sys
from pathlib import Path
from typing import NoReturn

from .fold import STATE_OF, fold, lane_done_is_early
from .log import append_event, read_events
from .model import EVENT_NAMES, EventError, make_event, validate_event
from .status import format_status, known_ids

LOCK_TIMEOUT = 5.0
EVENTS_FILE = Path(".melam") / "events.jsonl"


def find_root(start: Path) -> Path | None:
    """The nearest folder at or above `start` that holds melam.toml (K5)."""
    here = start.resolve()
    for folder in (here, *here.parents):
        if (folder / "melam.toml").is_file():
            return folder
    return None


def _quiet_streams() -> None:
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(errors="replace")


def _event(root: Path, args: argparse.Namespace) -> int:
    path = root / EVENTS_FILE
    e = make_event(args.id, args.event, by=args.by, ref=args.ref, note=args.note)
    problems = validate_event(e)
    if problems:
        print("; ".join(problems), file=sys.stderr)
        return 2
    current = fold(read_events(path).events).get(e.id)
    if lane_done_is_early(e, current):
        print(
            f"refused: {e.id} has an open PR; a lane's done counts only after the merge. "
            f"Record `merged` (by roshan) first.",
            file=sys.stderr,
        )
        return 1
    append_event(path, e, timeout=LOCK_TIMEOUT)
    state = STATE_OF.get(e.event)
    print(f"recorded {e.id} {e.event}" + (f" ({state})" if state else ""))
    return 0


def _status(root: Path, as_json: bool) -> int:
    res = read_events(root / EVENTS_FILE)
    print(format_status(fold(res.events), known_ids(root), res.skipped, as_json))
    return 0


def run(args: argparse.Namespace) -> int:
    """Serves both commands: `args.command` is "event" or "status"."""
    _quiet_streams()
    root = find_root(Path.cwd())
    if root is None:
        print("no melam.toml here or above; run melam from inside a project.", file=sys.stderr)
        return 2
    try:
        if args.command == "event":
            return _event(root, args)
        return _status(root, bool(args.json))
    except EventError as err:
        print(str(err), file=sys.stderr)
        return 2


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:  # one plain line, exit 2 (K6)
        self.exit(2, f"{self.prog}: {message}\n")


def build_parser() -> argparse.ArgumentParser:
    ap = _Parser(prog="melam", description="Melam events (K3)")
    sub = ap.add_subparsers(dest="command", required=True, parser_class=_Parser)
    ev = sub.add_parser("event", help="append one K3 event")
    ev.add_argument("id", help="WP-07, G1 or ACR-003")
    ev.add_argument("event", help="one of: " + ", ".join(EVENT_NAMES))
    ev.add_argument("--by", default="coordinator", help="lane:<name>, coordinator, roshan, melam")
    ev.add_argument("--ref", default="", help="#<pr>, ACR-<nnn> or a commit sha")
    ev.add_argument("--note", default="", help="at most 200 characters")
    st = sub.add_parser("status", help="folded state of every WP, gate and ACR")
    st.add_argument("--json", action="store_true")
    return ap


def main(argv: list[str] | None = None) -> int:
    try:
        args = build_parser().parse_args(argv)
    except SystemExit as stop:  # argparse already printed its one-line message
        return stop.code if isinstance(stop.code, int) else 2
    return run(args)
