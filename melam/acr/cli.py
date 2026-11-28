"""`melam acr ...` handler (K6): `run(args)` for the dispatcher, `main(argv)` for `python -m`.

Expected failures print one plain line on stderr: exit 1 (refused) or 2 (usage or environment).
"""

from __future__ import annotations

import argparse
import os
import sys

from melam.guard import gitio

from . import new


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="melam acr", description="Architecture change requests.")
    sub = p.add_subparsers(dest="acr_command", required=True)
    n = sub.add_parser("new", help="start an ACR on a new acr/ branch")
    n.add_argument("slug", help="lowercase words joined by '-' (a-z, 0-9, '-'; up to 40)")
    n.add_argument("--kind", choices=sorted(new.KINDS), default="minor")
    return p


def run(args: argparse.Namespace) -> int:
    """Handler for `melam acr new <slug> [--kind minor|major]`."""
    if getattr(args, "acr_command", "new") != "new":
        print("usage: melam acr new <slug> [--kind minor|major]", file=sys.stderr)
        return 2
    try:
        root = gitio.toplevel(os.getcwd())
        if root is None:
            raise new.EnvProblem("not inside a git repository")
        doc = new.new_acr(root, args.slug, getattr(args, "kind", "minor") or "minor")
    except new.Refused as e:
        print(f"refused: {e}", file=sys.stderr)
        return 1
    except (new.EnvProblem, gitio.GitError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    print(doc)
    return 0


def main(argv: list[str] | None = None) -> int:
    try:
        args = build_parser().parse_args(argv)
    except SystemExit as e:  # argparse already printed its one usage line
        return 2 if e.code else 0
    return run(args)
