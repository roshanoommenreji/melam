"""`melam brief`: build the resume brief, print it and refresh `.melam/brief.md`."""

from __future__ import annotations

import argparse
import io
import os
import re
import sys
from datetime import datetime
from pathlib import Path

from melam.events.cli import find_root

from .facts import gather
from .render import render_brief

BRIEF_FILE = Path(".melam") / "brief.md"
_MARK = re.compile(r"^<!-- generated (\S+) -->")


class BriefError(Exception):
    """The brief could not be written (exit 1)."""


def last_brief_time(path: Path) -> datetime | None:
    """The time in the first line of the previous brief, or None when there is none."""
    try:
        with path.open(encoding="utf-8", errors="replace") as fh:
            first = fh.readline()
    except OSError:
        return None
    m = _MARK.match(first)
    if m is None:
        return None
    try:
        moment = datetime.fromisoformat(m.group(1))
    except ValueError:
        return None
    return moment if moment.tzinfo is not None else None


def build_text(root: Path, *, now: datetime | None = None) -> str:
    return render_brief(gather(root, last_brief_time(root / BRIEF_FILE), now=now))


def _write(root: Path, text: str) -> Path:
    path = root / BRIEF_FILE
    tmp = path.with_name("brief.md.tmp")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with tmp.open("w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        os.replace(tmp, path)
    except OSError as err:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise BriefError(f"cannot write .melam/brief.md: {err.strerror or 'error'}") from err
    return path


def write_brief(root: Path, *, now: datetime | None = None) -> Path:
    """Build the brief, write `.melam/brief.md` and return its path."""
    return _write(root, build_text(root, now=now))


def run(args: argparse.Namespace) -> int:
    """Serves `melam brief` (no `--wp`; the dispatcher sends `--wp` to the lanes package)."""
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(errors="replace")
    root = find_root(Path.cwd())
    if root is None:
        print("no melam.toml here or above; run melam from inside a project.", file=sys.stderr)
        return 2
    text = build_text(root)
    try:
        _write(root, text)
    except BriefError as err:
        print(str(err), file=sys.stderr)
        return 1
    sys.stdout.write(text)
    return 0


def main(argv: list[str] | None = None) -> int:
    """`python -m melam.brief`: the same command with its own parser."""
    ap = argparse.ArgumentParser(prog="melam brief", description="Resume brief (C08)")
    try:
        args = ap.parse_args(argv)
    except SystemExit as stop:
        return stop.code if isinstance(stop.code, int) else 2
    args.wp = None
    return run(args)
