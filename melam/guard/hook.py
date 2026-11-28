"""PreToolUse hook (contract K8). Deny = JSON on stdout, exit 0. Allow = no output, exit 0."""

from __future__ import annotations

import json
import os
import sys
from typing import Any

from . import gitio, lock, rules

_MERGE_MSG = (
    "Claude must not merge or push to main: the merge is Roshan's approval. Push your branch "
    "(`git push -u origin <branch>`) and open the PR with `gh pr create`."
)
_OPEN_FAILED = (
    "{rel} is a baseline path and the baseline cannot be read ({why}), so the edit is blocked "
    "(fail closed: blueprint/architecture/, blueprint/contracts/, melam/guard/, BASELINE.lock, "
    "install-hooks.sh, .claude/settings.json, plugin/hooks/hooks.json). Retry once "
    "`python -m melam.guard status` works."
)


def _fs_root(start: str) -> str | None:
    d = os.path.abspath(start)
    while True:
        if os.path.exists(os.path.join(d, ".git")):
            return d.replace("\\", "/")
        parent = os.path.dirname(d)
        if parent == d:
            return None
        d = parent


def _fs_main(root: str) -> tuple[bool, bool]:
    """(origin/main exists, main exists) read from .git without running git; unsure = True."""
    g = os.path.join(root, ".git")
    if not os.path.isdir(g):
        return True, True
    packed = ""
    try:
        with open(os.path.join(g, "packed-refs"), encoding="utf-8", errors="replace") as fh:
            packed = fh.read()
    except OSError:
        pass
    origin = os.path.isfile(os.path.join(g, "refs", "remotes", "origin", "main")) or (
        " refs/remotes/origin/main\n" in packed
    )
    main = os.path.isfile(os.path.join(g, "refs", "heads", "main")) or (
        " refs/heads/main\n" in packed
    )
    return origin, main


def acr_doc_exists(root: str, branch: str) -> bool:
    aid = rules.acr_id(branch)
    if aid is None:
        return False
    try:
        names = os.listdir(os.path.join(root, "blueprint", "changes"))
    except OSError:
        return False
    return any(n.startswith(aid + "-") and n.endswith(".md") for n in names)


def _cwd(payload: dict[str, Any]) -> str:
    c = payload.get("cwd")
    return c if isinstance(c, str) and c else os.getcwd()


def _failed_closed(raws: list[str], cwd: str, why: str) -> str | None:
    root = _fs_root(cwd)
    if root is None or not any(_fs_main(root)):
        return None
    for raw in raws:
        rel = rules.to_repo_relative(raw, root, cwd)
        if rel is not None and rules.fail_closed_path(rel):
            return _OPEN_FAILED.format(rel=rel, why=why)
    return None


def _file_tool(ti: dict[str, Any], cwd: str) -> str | None:
    raw = ti.get("file_path") or ti.get("notebook_path")
    if not isinstance(raw, str) or not raw:
        return None
    try:
        root = gitio.toplevel(cwd)
        if root is None:
            return _failed_closed([raw], cwd, "git refused")
        rel = rules.to_repo_relative(raw, root, cwd)
        if not rel:
            return None
        eff = lock.effective_lock(root)
        if eff is None or not rules.is_frozen(rel, rules.frozen_index(eff.lock.files)):
            return None
        br = gitio.branch(root)
        return rules.file_edit_reason(rel, eff.lock.version, br, acr_doc_exists(root, br))
    except (gitio.GitError, lock.LockError, OSError) as e:
        return _failed_closed([raw], cwd, str(e))


def _shell_tool(command: str, cwd: str) -> str | None:
    facts = rules.analyse_shell(command)
    if facts.gh_pr_merge:
        return "`gh pr merge` is blocked. " + _MERGE_MSG
    if not (facts.git_merge or facts.pushes or facts.write_targets):
        return None
    try:
        root = gitio.toplevel(cwd)
        if root is None:
            return _shell_failed_closed(facts, cwd, "git refused")
        br = gitio.branch(root)
        if facts.git_merge and br == "main":
            return "`git merge` on main is blocked. " + _MERGE_MSG
        if facts.pushes and any(rules.push_hits_main(p, br) for p in facts.pushes):
            if "refs/remotes/origin/main" in gitio.existing_refs(root):
                return "A push to main is blocked. " + _MERGE_MSG
        if facts.write_targets and rules.acr_id(br) is None:
            rels = [
                (r, d)
                for raw, d in facts.write_targets
                if (r := rules.to_repo_relative(raw, root, cwd))
            ]
            if rels:
                eff = lock.effective_lock(root)
                if eff is not None:
                    listed = rules.frozen_index(eff.lock.files)
                    for rel, destructive in rels:
                        if rules.touches_frozen(rel, listed, destructive):
                            return rules.file_edit_reason(rel, eff.lock.version, br, False)
        return None
    except (gitio.GitError, lock.LockError, OSError) as e:
        return _shell_failed_closed(facts, cwd, str(e))


def _shell_failed_closed(facts: rules.ShellFacts, cwd: str, why: str) -> str | None:
    root = _fs_root(cwd)
    if root is not None and _fs_main(root)[0]:
        if any(rules.push_hits_main(p, "") for p in facts.pushes):
            return "A push to main is blocked. " + _MERGE_MSG
    return _failed_closed([raw for raw, _ in facts.write_targets], cwd, why)


def decide(payload: object) -> str | None:
    """Return a denial reason, or None to allow."""
    if not isinstance(payload, dict):
        return None
    tool, ti = payload.get("tool_name"), payload.get("tool_input")
    if not isinstance(tool, str) or not isinstance(ti, dict):
        return None
    cwd = _cwd(payload)
    if tool in rules.FILE_TOOLS:
        return _file_tool(ti, cwd)
    if tool in rules.SHELL_TOOLS:
        cmd = ti.get("command")
        return _shell_tool(cmd, cwd) if isinstance(cmd, str) and cmd else None
    return None


def main() -> int:
    gitio.set_deadline(1.5)
    try:
        payload = json.loads(sys.stdin.buffer.read().decode("utf-8-sig"))
        reason = decide(payload)
    except Exception:  # never break unrelated tools
        return 0
    if reason:
        out = {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": reason,
            }
        }
        sys.stdout.write(json.dumps(out) + "\n")
    return 0
