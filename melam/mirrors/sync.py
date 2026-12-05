"""`melam sync`: one idempotent run that mirrors the repo into ROADMAP, Jira and Confluence.

    melam sync [--apply] [--create-space] [--create-project]
    python -m melam.mirrors.sync [--apply] [--create-space] [--create-project] [--repo PATH]

The steps run in this order: ROADMAP.md (rendered by the plan engine), the Jira project, then the
Confluence space. A dry run (the default) sends GET requests only and writes nothing. `--apply`
writes. A missing Confluence space is created only with `--create-space --apply`, a missing Jira
project only with `--create-project --apply`; without its flag that half is reported and skipped.
Exit codes (K6): 0 done, 1 a check failed or an action was refused, 2 usage or environment.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from urllib.parse import urlsplit

from . import baseline as baseline_mod
from . import confluence, jira, plan, roadmap, state
from .client import Client
from .env import load_env
from .errors import MirrorError
from .http import Send
from .http import send as default_send
from .roadmap import Renderer

__all__ = ["load_env", "main", "run"]


def _parser(prog: str = "python -m melam.mirrors.sync") -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog=prog,
        description="Mirror the repo to ROADMAP, Jira and Confluence. A dry run (GET only) is "
        "the default.",
    )
    p.add_argument("--apply", action="store_true", help="write to ROADMAP, Jira and Confluence")
    p.add_argument("--create-space", action="store_true", help="with --apply: create the space")
    p.add_argument("--create-project", action="store_true", help="with --apply: create the project")
    p.add_argument("--repo", default=".", help="repository root (default: the current folder)")
    return p


def _scrub(message: str, env: dict[str, str]) -> str:
    """Belt and braces: no message ever carries the site, the login or the token."""
    host = urlsplit(env.get("JIRA_SITE_URL", "")).netloc
    for secret in (
        env.get("JIRA_SITE_URL", ""),
        host,
        env.get("JIRA_EMAIL", ""),
        env.get("JIRA_API_TOKEN", ""),
    ):
        if secret:
            message = message.replace(secret, "<hidden>")
    return message


def _page_line(ops: list[confluence.PageOp]) -> str:
    count = {a: sum(1 for o in ops if o.action == a) for a in ("create", "update", "unchanged")}
    skipped = [o.spec.source or o.spec.title for o in ops if o.action == "skipped"]
    line = (
        f"pages: {count['create']} create, {count['update']} update, "
        f"{count['unchanged']} unchanged, {len(skipped)} skipped"
    )
    return line + (f" (source missing: {', '.join(skipped)})" if skipped else "")


def _jira_line(jp: jira.JiraPlan) -> str:
    def kind(name: str) -> str:
        ops = [o for o in jp.issues if o.spec.kind == name]
        return (
            f"{sum(1 for o in ops if o.action == 'create')} create, "
            f"{sum(1 for o in ops if o.action == 'update')} update"
        )

    return (
        f"epics: {kind('Epic')} · stories: {kind('Story')} · tasks: {kind('Task')} "
        f"· links: {sum(1 for lk in jp.links if not lk.exists)} create "
        f"· to Done: {sum(1 for o in jp.issues if o.to_done)}"
    )


def _jira_pending(jp: jira.JiraPlan) -> int:
    return (
        sum(1 for o in jp.issues if o.action in ("create", "update"))
        + sum(1 for lk in jp.links if not lk.exists)
        + sum(1 for o in jp.issues if o.to_done)
    )


class _Tally:
    """What a run did (`--apply`) or would do (a dry run)."""

    def __init__(self) -> None:
        self.created = self.updated = self.moved = self.restricted = 0
        self.pending = 0


def _sync(
    args: argparse.Namespace,
    repo: Path,
    creds: dict[str, str],
    send: Send,
    render: Renderer,
    out: Callable[[str], None],
) -> None:
    apply = bool(args.apply)
    cfg = plan.load_config(repo)
    work = plan.load_work(repo)
    waves = plan.compute_waves(work)
    states, skipped = plan.fold_events(repo / ".melam" / "events.jsonl")
    if skipped:
        out(f"events: {skipped} unreadable line(s) skipped")
    approved = baseline_mod.read_baseline(repo)
    pages = plan.page_specs(repo, work, approved)
    issues = plan.issue_specs(work, waves, states)
    client = Client(
        creds["JIRA_SITE_URL"],
        creds["JIRA_EMAIL"],
        creds["JIRA_API_TOKEN"],
        send,
        read_only=not apply,
    )
    tally = _Tally()

    # 1. ROADMAP
    existed = (repo / roadmap.TARGET).exists()
    changed = roadmap.step(repo, apply=apply, render=render, out=out)
    tally.pending += changed
    if apply and changed:
        tally.updated += int(existed)
        tally.created += int(not existed)

    # 2. Jira
    project = cfg.jira_project
    exists = jira.project_exists(client, project)
    if not exists and apply and args.create_project:
        jira.create_project(client, project, cfg.project_name)
        tally.created += 1
        exists = True
        out(f"Jira project {project}: created")
    elif not exists and args.create_project:
        out(f"Jira project {project}: missing (would be created: add --apply)")
        tally.pending += 1
    elif not exists:
        out(f"Jira project {project}: missing (run with --create-project --apply)")
    else:
        out(f"Jira project {project}: exists")
    map_path = repo / ".melam" / "jira-map.json"
    mapping = {k: v for k, v in state.load(map_path).items() if isinstance(v, str)}
    jp = jira.plan_jira(client, project, issues, exists, mapping)
    out(_jira_line(jp))
    if not apply and (exists or args.create_project):
        tally.pending += _jira_pending(jp)
    if apply and exists:
        c, u, m = jira.apply_jira(client, project, jp, map_path, out)
        tally.created, tally.updated, tally.moved = (
            tally.created + c,
            tally.updated + u,
            tally.moved + m,
        )

    # 3. Confluence
    try:
        key = cfg.confluence_space
        space = confluence.find_space(client, key)
        if space is None and apply and args.create_space:
            space = confluence.create_space(client, key, cfg.project_name)
            tally.created += 1
            out(f"Confluence space {key}: created")
        elif space is None and args.create_space:
            out(f"Confluence space {key}: missing (would be created: add --apply)")
            tally.pending += 1
        elif space is None:
            out(f"Confluence space {key}: missing (run with --create-space --apply)")
        else:
            out(f"Confluence space {key}: exists")
        page_state = repo / ".melam" / "confluence-map.json"
        ops = confluence.plan_pages(client, space, pages, state.load(page_state))
        out(_page_line(ops))
        if not apply and (space is not None or args.create_space):
            tally.pending += sum(1 for o in ops if o.action in ("create", "update"))
        if apply and space is not None:
            c, u = confluence.apply_pages(client, space, ops, page_state, out)
            tally.created, tally.updated = tally.created + c, tally.updated + u
        if approved is not None and space is not None:
            owner = confluence.owner_account(client)
            rops = confluence.plan_restrictions(client, ops, owner)
            todo = sum(1 for r in rops if r.action == "set")
            out(
                f"restrictions: {todo} to set (edit by the owner only), "
                f"{len(rops) - todo} unchanged"
            )
            if apply:
                tally.restricted += confluence.apply_restrictions(client, rops, owner, out)
            else:
                tally.pending += todo

    except confluence.ConfluenceDeactivated as exc:
        out(f"Confluence: skipped ({exc}); Jira and ROADMAP are unaffected")

    if apply:
        total = tally.created + tally.updated + tally.moved + tally.restricted
        out(
            f"applied: {total} changes ({tally.created} creates, {tally.updated} updates, "
            f"{tally.moved} to Done, {tally.restricted} restricted)"
        )
    else:
        out(
            f"dry run: {tally.pending} changes pending (nothing was written; "
            "add --apply to write)"
        )


def run(
    args: argparse.Namespace,
    *,
    repo: Path | str | None = None,
    send: Send | None = None,
    env: dict[str, str] | None = None,
    render: Renderer | None = None,
    out: Callable[[str], None] = print,
) -> int:
    """The `melam sync` handler (wiring table). Returns the exit code; an expected failure prints
    one plain line on stderr and never a traceback."""
    root = Path(repo if repo is not None else getattr(args, "repo", "."))
    secrets: dict[str, str] = dict(env) if env else {}
    try:
        if env is None:
            secrets = load_env(root / ".env")
        _sync(args, root, secrets, send or default_send, render or roadmap.engine_render, out)
    except MirrorError as exc:
        print(_scrub(str(exc), secrets), file=sys.stderr)
        return exc.exit_code
    return 0


def main(
    argv: Sequence[str] | None = None,
    *,
    send: Send | None = None,
    env: dict[str, str] | None = None,
    render: Renderer | None = None,
) -> int:
    args = _parser().parse_args(argv)
    for stream in (sys.stdout, sys.stderr):  # a Windows console must not fail on a dash
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(errors="replace")
    return run(args, send=send, env=env, render=render)


if __name__ == "__main__":
    sys.exit(main())
