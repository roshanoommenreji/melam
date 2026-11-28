"""`melam retro [--json] [--write]` (K6). A missed target is a result, not an error (exit 0)."""

from __future__ import annotations

import argparse
import io
import sys
import tomllib
from datetime import datetime
from pathlib import Path
from typing import NoReturn

from melam.events import EventError
from melam.events.cli import find_root

from . import gitfacts
from .metrics import build_context, compute_all
from .render import render_json, render_text


def _quiet_streams() -> None:
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(errors="replace")


def _project_name(root: Path) -> str:
    try:
        data = tomllib.loads((root / "melam.toml").read_text(encoding="utf-8"))
        return str(data.get("project", {}).get("name") or root.name)
    except (OSError, ValueError):
        return root.name


def _baseline_version(root: Path) -> str:
    try:
        data = tomllib.loads((root / "blueprint" / "BASELINE.lock").read_text(encoding="utf-8"))
        return str(data.get("version") or "none")
    except (OSError, ValueError):
        return "none"


def run(args: argparse.Namespace) -> int:
    _quiet_streams()
    root = find_root(Path.cwd())
    if root is None:
        print("no melam.toml here or above; run melam from inside a project.", file=sys.stderr)
        return 2
    now = datetime.now().astimezone()
    try:
        gitfacts.check_repo(root)
        ctx = build_context(root, now)
        metrics = compute_all(ctx)
    except gitfacts.NotARepo:
        print("not a git repository; metrics 3, 4, 5 need history", file=sys.stderr)
        return 2
    except gitfacts.GitMissing as err:
        print(f"{err}; metrics 3, 4, 5 need git", file=sys.stderr)
        return 2
    except (gitfacts.GitError, EventError) as err:
        print(f"cannot read the project history: {err}", file=sys.stderr)
        return 1
    text = render_text(
        metrics,
        date=now.date().isoformat(),
        project=_project_name(root),
        baseline=_baseline_version(root),
        skipped=ctx.skipped,
    )
    as_json = bool(args.json)
    print(render_json(metrics, skipped=ctx.skipped) if as_json else text.rstrip("\n"))
    if args.write:
        rel = f"docs/retro/{now.date().isoformat()}-retro.md"
        target = root / rel
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(text.encode("utf-8"))
        except OSError as err:
            print(f"cannot write {rel}: {err.strerror or 'error'}", file=sys.stderr)
            return 2
        print(f"wrote {rel}", file=sys.stderr if as_json else sys.stdout)
    return 0


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:  # one plain line, exit 2 (K6)
        self.exit(2, f"{self.prog}: {message}\n")


def build_parser() -> argparse.ArgumentParser:
    ap = _Parser(prog="melam retro", description="Pilot metrics from events and git (K3)")
    ap.add_argument("--json", action="store_true", help="JSON instead of Markdown")
    ap.add_argument("--write", action="store_true", help="also save docs/retro/<date>-retro.md")
    ap.set_defaults(command="retro")
    return ap


def main(argv: list[str] | None = None) -> int:
    try:
        args = build_parser().parse_args(argv)
    except SystemExit as stop:  # argparse already printed its one-line message
        return stop.code if isinstance(stop.code, int) else 2
    return run(args)
