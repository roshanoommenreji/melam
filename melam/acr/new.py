"""`melam acr new`: start an ACR in one command (contracts K6 and K8, LLD C06).

Picks the next free ACR number, creates `acr/ACR-nnn-<slug>` from an up-to-date `origin/main` and
writes the K8 document template. It leaves the lock to `python -m melam.guard lock`.
"""

from __future__ import annotations

import os
import re

from melam.guard import gitio, lock, rules

SLUG_RE = re.compile(r"^[a-z0-9-]{1,40}$")
_NUM_RE = re.compile(r"(?:^|/)ACR-(\d{3})(?:-|\.md$|$)")
CHANGES_DIR = "blueprint/changes"
KINDS = {"minor": "minor (additive)", "major": "major (breaks something)"}


class Refused(Exception):
    """The request cannot be done as asked (exit 1)."""


class EnvProblem(Exception):
    """Usage or environment problem: not a repo, no origin, git failed (exit 2)."""


def _git(root: str, *args: str, timeout: float = 60.0) -> str:
    try:
        p = gitio.run(list(args), root, timeout=timeout)
    except gitio.GitError as e:
        raise EnvProblem(f"git failed: {e}") from e
    if p.returncode != 0:
        msg = p.stderr.decode("utf-8", "replace").strip().splitlines()
        raise EnvProblem(f"git {args[0]} failed" + (f": {msg[-1]}" if msg else ""))
    return p.stdout.decode("utf-8", "replace").strip()


def check_slug(slug: str) -> None:
    if not SLUG_RE.match(slug):
        raise Refused(f"bad slug {slug!r}: use 1 to 40 characters from a-z, 0-9 and '-'")


def used_numbers(root: str) -> set[int]:
    """ACR numbers taken by docs (origin/main and this tree) and by local or remote branches."""
    names: list[str] = []
    ls = _git(root, "ls-tree", "-r", "--name-only", "origin/main", "--", CHANGES_DIR + "/")
    names += ls.splitlines()
    try:
        names += os.listdir(os.path.join(root, *CHANGES_DIR.split("/")))
    except OSError:
        pass
    refs = _git(
        root, "for-each-ref", "--format=%(refname)", "refs/heads/acr", "refs/remotes/origin/acr"
    )
    names += refs.splitlines()
    return {int(m.group(1)) for n in names if (m := _NUM_RE.search(n))}


def next_version(root: str, kind: str) -> tuple[str, str]:
    """(from, to) for the doc's Version row, read from the lock on origin/main."""
    try:
        eff = lock.effective_lock(root, "origin/main")
    except lock.LockError as e:
        raise EnvProblem(f"origin/main has an unreadable BASELINE.lock ({e})") from e
    if eff is None:
        return "(none)", "ARCH-1.0"
    parsed = rules.parse_version(eff.lock.version)
    if parsed is None:  # parse_lock already guarantees this
        raise EnvProblem("origin/main has a BASELINE.lock without a valid version")
    major, minor = parsed
    target = f"ARCH-{major + 1}.0" if kind == "major" else f"ARCH-{major}.{minor + 1}"
    return eff.lock.version, target


def render_doc(num: int, slug: str, kind: str, old: str, new_version: str) -> str:
    title = slug.replace("-", " ").capitalize()
    return f"""# ACR-{num:03d}: {title}

| Field | Value |
|---|---|
| Kind | {KINDS[kind]} |
| Version | {old} → {new_version} |
| Affects | the frozen paths changed |
| Impact | the WPs and lanes affected (from `melam graph impact`) |
| Status | proposed. Approval = Roshan merges this PR; closing it rejects it |

## Why

## Change

## Alternatives considered

## Impact

## Migration

## Rollback
"""


def new_acr(root: str, slug: str, kind: str = "minor") -> str:
    """Create the branch and the doc; return the doc's repo-relative POSIX path."""
    check_slug(slug)
    if kind not in KINDS:
        raise Refused(f"unknown kind {kind!r}: use minor or major")
    if _git(root, "status", "--porcelain", "--untracked-files=no"):
        raise Refused("uncommitted changes: commit or stash them first")
    if not _git(root, "remote").split().count("origin"):
        raise EnvProblem("this repository has no 'origin' remote")
    _git(root, "fetch", "--prune", "--quiet", "origin")
    if not gitio.ref_exists(root, "origin/main"):
        raise EnvProblem("origin/main does not exist: push main first")
    num = max(used_numbers(root), default=0) + 1
    old, new_version = next_version(root, kind)
    branch = f"acr/ACR-{num:03d}-{slug}"
    _git(root, "switch", "--quiet", "--no-track", "-c", branch, "origin/main")
    rel = f"{CHANGES_DIR}/ACR-{num:03d}-{slug}.md"
    path = os.path.join(root, *rel.split("/"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(render_doc(num, slug, kind, old, new_version).encode("utf-8"))
    return rel
