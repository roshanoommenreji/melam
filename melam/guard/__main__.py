"""`python -m melam.guard <hook|pre-commit|verify|lock|status>` (contracts K6, K8).

Exit codes: 0 ok, 1 refused or check failed (one plain line each on stderr), 2 usage/environment.
"""

from __future__ import annotations

import argparse
import datetime
import io
import os
import re
import sys

from . import gitio, hook, lock, rules


class EnvError(Exception):
    """Usage or environment problem (exit 2)."""


def _fail(lines: list[str]) -> int:
    for line in lines:
        print(line, file=sys.stderr)
    return 1


def _root() -> str:
    root = gitio.toplevel(os.getcwd())
    if root is None:
        raise EnvError("not inside a git repository")
    return root


def _acr_doc(root: str, branch: str, staged_ok: bool) -> str | None:
    aid = rules.acr_id(branch)
    if aid is None:
        return None
    names = (
        gitio.tracked(root, f"blueprint/changes/{aid}-*.md") if staged_ok else []
    ) + [
        f"blueprint/changes/{n}"
        for n in _listdir(os.path.join(root, "blueprint", "changes"))
        if n.startswith(aid + "-") and n.endswith(".md")
    ]
    return sorted(names)[0] if names else None


def _listdir(path: str) -> list[str]:
    try:
        return os.listdir(path)
    except OSError:
        return []


# --------------------------------------------------------------------------- pre-commit


def cmd_pre_commit() -> int:
    root = _root()
    br = gitio.branch(root)
    if br == "main" and gitio.has_head(root):
        return _fail(["Commit on main refused: work on a branch (git switch -c wp/<id>). "
                      "Only a repository's first commit may go on main."])
    names = gitio.staged_names(root)
    eff = lock.effective_lock(root)
    if eff is not None:
        listed = rules.frozen_index(eff.lock.files)
        frozen = [n for n in names if rules.is_frozen(n, listed)]
        if frozen:
            reason = rules.file_edit_reason(
                frozen[0], eff.lock.version, br, _acr_doc(root, br, True) is not None
            )
            if reason:
                return _fail([reason])
    if rules.LOCK_PATH in names:
        blob = gitio.staged_content(root, rules.LOCK_PATH)
        if blob is None:
            return _fail(["BASELINE.lock must not be deleted; change it through an ACR."])
        new = lock.parse_lock(blob.decode("utf-8", "replace"))
        bad = lock.hash_problems(new, lambda p: gitio.staged_content(root, p))
        if bad:
            return _fail([f"{bad[0]} (staged content). Run `python -m melam.guard lock`."])
        if eff is not None and rules.bump_kind(eff.lock.version, new.version) is None:
            return _fail(
                [f"BASELINE.lock version {new.version} must be higher than {eff.lock.version} "
                 f"on {eff.ref}."]
            )
    return 0


# --------------------------------------------------------------------------- verify


def cmd_verify(base_arg: str | None, branch_arg: str | None) -> int:
    root = _root()
    base = base_arg
    if base is not None:
        if not gitio.ref_exists(root, base):
            raise EnvError(f"base ref {base} not found (fetch it first)")
    else:
        base = lock.effective_ref(root)
    eff = lock.effective_lock(root, base) if base else None
    tree = lock.read_tree_lock(root)
    problems: list[str] = []
    if eff is None:  # Inception: the lock in the tree must match its files
        if tree is not None:
            problems += lock.tree_problems(root, tree)
        return _fail(problems) if problems else 0
    assert base is not None
    listed = rules.frozen_index(eff.lock.files)
    changed = [n for n in gitio.diff_names(root, base) if rules.is_frozen(n, listed)]
    if tree is None:
        problems.append("blueprint/BASELINE.lock is missing")
    elif not changed:
        problems += lock.tree_problems(root, tree)
    else:
        problems += _verify_acr(root, eff, tree, changed, base, branch_arg)
    return _fail(problems) if problems else 0


def _verify_acr(
    root: str,
    eff: lock.Effective,
    tree: lock.Lock,
    changed: list[str],
    base: str,
    branch_arg: str | None,
) -> list[str]:
    br = branch_arg or os.environ.get("GITHUB_HEAD_REF") or gitio.branch(root)
    old, out = eff.lock.version, []
    doc = _acr_doc(root, br, False)
    if rules.acr_id(br) is None:
        out.append(
            f"{changed[0]} is frozen at {old} but branch '{br or 'detached'}' is not "
            "acr/ACR-nnn-<slug>: open an ACR."
        )
    elif doc is None:
        out.append(f"No blueprint/changes/{rules.acr_id(br)}-*.md for {br}: write the ACR doc.")
    if rules.LOCK_PATH not in changed:
        out.append(f"BASELINE.lock not updated: run `python -m melam.guard lock --version "
                   f"{rules.next_minor(old)}`.")
    out += lock.tree_problems(root, tree)
    got = rules.bump_kind(old, tree.version)
    if got is None:
        out.append(f"Lock version {tree.version} is not higher than {old} on {base}.")
    elif doc is not None:
        with open(os.path.join(root, *doc.split("/")), encoding="utf-8", errors="replace") as fh:
            want = rules.parse_kind(fh.read())
        if want is None:
            out.append(f"{doc} has no 'Kind' row (minor or major).")
        elif want != got:
            out.append(f"{doc} says {want} but the lock goes {old} -> {tree.version} ({got}).")
    return out


# --------------------------------------------------------------------------- lock / status


def cmd_lock(version: str | None) -> int:
    root = _root()
    eff = lock.effective_lock(root)
    br = gitio.branch(root)
    if eff is not None and rules.acr_id(br) is None:
        return _fail(
            [f"Baseline {eff.lock.version} is in force: re-lock only on an acr/ACR-nnn-<slug> "
             "branch."]
        )
    version = version or (rules.next_minor(eff.lock.version) if eff else "ARCH-1.0")
    if rules.parse_version(version) is None:
        raise EnvError(f"bad version {version!r}: expected ARCH-<major>.<minor>")
    if eff is not None and rules.bump_kind(eff.lock.version, version) is None:
        return _fail([f"Version {version} must be higher than {eff.lock.version}."])
    n = lock.write_lock(root, version, datetime.date.today().isoformat())
    print(f"Wrote blueprint/BASELINE.lock {version} ({n} files).")
    return 0


def cmd_status() -> int:
    root = _root()
    eff = lock.effective_lock(root)
    if eff is None:
        print("No baseline in force yet (Inception).")
        return 0
    n = len(eff.lock.files)
    print(f"Baseline {eff.lock.version} ({n} files) in force on {eff.ref}.")
    bad = lock.tree_problems(root, eff.lock)
    print("Working tree: matches the lock." if not bad else
          f"Working tree: differs from the lock ({len(bad)} problem(s); first: {bad[0]}).")
    rec = gitio.last_commit_touching(root, eff.ref, rules.LOCK_PATH)
    if rec is None:
        print("Approval record: not found in git history.")
    else:
        sha, author, date, subject = rec
        pr = re.search(r"^Merge pull request #(\d+) |\(#(\d+)\)$", subject)
        extra = f", PR #{pr.group(1) or pr.group(2)}" if pr else ""
        print(f"Approved by the merge {sha} ({author}, {date}{extra}): {subject}")
    return 0


# --------------------------------------------------------------------------- entry


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m melam.guard", description="Melam baseline guard")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("hook", help="Claude Code PreToolUse hook (JSON on stdin)")
    sub.add_parser("pre-commit", help="git pre-commit check")
    v = sub.add_parser("verify", help="CI arch-verify check")
    v.add_argument("--base", help="base ref (default origin/main, else main)")
    v.add_argument("--branch", help="branch name override (default $GITHUB_HEAD_REF, else HEAD)")
    lk = sub.add_parser("lock", help="write blueprint/BASELINE.lock")
    lk.add_argument("--version", help="ARCH-x.y")
    sub.add_parser("status", help="effective baseline and its approval record")
    args = ap.parse_args(argv)
    if args.cmd == "hook":
        return hook.main()
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(errors="replace")
    try:
        if args.cmd == "pre-commit":
            return cmd_pre_commit()
        if args.cmd == "verify":
            return cmd_verify(args.base, args.branch)
        if args.cmd == "lock":
            return cmd_lock(args.version)
        return cmd_status()
    except EnvError as e:
        print(str(e), file=sys.stderr)
        return 2
    except gitio.GitError as e:
        print(f"git failed: {e}", file=sys.stderr)
        return 2
    except lock.LockError as e:
        print(str(e), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
