"""Pure baseline rules (contract K8). No I/O: strings in, decisions out."""

from __future__ import annotations

import fnmatch
import posixpath
import re
from collections.abc import Collection, Iterable
from dataclasses import dataclass

ACR_BRANCH_RE = re.compile(r"^acr/(ACR-\d{3})-[a-z0-9-]+$")
VERSION_RE = re.compile(r"^ARCH-(\d+)\.(\d+)$")
LOCK_PATH = "blueprint/BASELINE.lock"
FROZEN_DIRS = ("blueprint/architecture/", "blueprint/contracts/")
GUARD_DIR = "melam/guard/"
# The enforcement files a project freezes unless its melam.toml says otherwise ([guard].files,
# K5). They are frozen when the lock lists them, not by name (K8 rule 2, ACR-004).
DEFAULT_ENFORCEMENT_FILES = (
    "scripts/dev/install-hooks.sh",
    ".claude/settings.json",
    "plugin/hooks/hooks.json",
    ".github/workflows/ci.yml",
)
FROZEN_FILES = DEFAULT_ENFORCEMENT_FILES  # the old name
FAIL_CLOSED_DIRS = ("blueprint/architecture/", "blueprint/contracts/", "melam/guard/")
FAIL_CLOSED_FILES = (
    "blueprint/baseline.lock",
    "scripts/dev/install-hooks.sh",
    ".claude/settings.json",
    "plugin/hooks/hooks.json",
    ".github/workflows/ci.yml",
)
FILE_TOOLS = frozenset({"Edit", "Write", "MultiEdit", "NotebookEdit"})
SHELL_TOOLS = frozenset({"Bash", "PowerShell"})

# --------------------------------------------------------------------------- branches / versions


def acr_id(branch: str) -> str | None:
    m = ACR_BRANCH_RE.match(branch)
    return m.group(1) if m else None


def parse_version(v: str) -> tuple[int, int] | None:
    m = VERSION_RE.match(v)
    return (int(m.group(1)), int(m.group(2))) if m else None


def next_minor(v: str) -> str:
    p = parse_version(v)
    return f"ARCH-{p[0]}.{p[1] + 1}" if p else "ARCH-1.1"


def bump_kind(old: str, new: str) -> str | None:
    """'minor' (same major, higher minor), 'major' (higher major) or None (not a bump)."""
    a, b = parse_version(old), parse_version(new)
    if a is None or b is None:
        return None
    if b[0] > a[0]:
        return "major"
    if b[0] == a[0] and b[1] > a[1]:
        return "minor"
    return None


def parse_kind(acr_doc: str) -> str | None:
    m = re.search(r"^\|\s*Kind\s*\|\s*(minor|major)", acr_doc, re.IGNORECASE | re.MULTILINE)
    return m.group(1).lower() if m else None


# --------------------------------------------------------------------------- paths


def canonical(p: str) -> str:
    """Forward slashes; Git-Bash/MSYS `/c/x` and `//?/C:/x` become `c:/x`."""
    p = p.strip().replace("\\", "/")
    if p.startswith("//?/"):
        p = p[4:]
    m = re.match(r"^(?:/cygdrive)?/([A-Za-z])(/.*)?$", p)
    if m:
        p = f"{m.group(1)}:{m.group(2) or '/'}"
    return p


def _is_abs(p: str) -> bool:
    return p.startswith("/") or re.match(r"^[A-Za-z]:/", p) is not None


def to_repo_relative(raw: str, root: str, cwd: str | None) -> str | None:
    """Repo-relative POSIX path (original case kept), or None when outside the repo."""
    p = canonical(raw)
    r = canonical(root).rstrip("/")
    if not _is_abs(p):
        p = (canonical(cwd).rstrip("/") if cwd else r) + "/" + p
    p = posixpath.normpath(p)
    if p.casefold() == r.casefold():
        return ""
    if p.casefold().startswith(r.casefold() + "/"):
        return p[len(r) + 1 :]
    return None


def fail_closed_path(rel: str) -> bool:
    """Paths denied when the baseline cannot be read (K8 rule 3)."""
    low = rel.casefold()
    return low in FAIL_CLOSED_FILES or any(low.startswith(d) for d in FAIL_CLOSED_DIRS)


# --------------------------------------------------------------------------- frozen set


def frozen_index(files: Iterable[str]) -> frozenset[str]:
    return frozenset(f.casefold() for f in files)


def matches_pattern(rel: str) -> bool:
    """Frozen by shape: the lock, the baseline folders, the guard's own modules.

    Enforcement files are not here: they are frozen when the lock lists them (`is_frozen`).
    """
    low = rel.casefold()
    if low == LOCK_PATH.casefold():
        return True
    if any(low.startswith(d) for d in FROZEN_DIRS):
        return True
    return low.startswith(GUARD_DIR) and low.endswith(".py") and "/" not in low[len(GUARD_DIR) :]


def is_frozen(rel: str, listed: Collection[str]) -> bool:
    """`listed` is a frozen_index() of the lock's files."""
    return matches_pattern(rel) or rel.casefold() in listed


def touches_frozen(rel: str, listed: Collection[str], destructive: bool) -> bool:
    """For shell targets: also globs, the frozen dirs themselves, and (destructive) parents."""
    low = rel.casefold().rstrip("/")
    if not low or low.startswith(".."):
        return False
    if any(ch in low for ch in "*?["):
        return any(fnmatch.fnmatchcase(f, low) for f in listed) or any(
            fnmatch.fnmatchcase(d + "x", low) for d in (*FROZEN_DIRS, GUARD_DIR)
        )
    if is_frozen(low, listed) or low + "/" in (*FROZEN_DIRS, GUARD_DIR):
        return True
    if destructive:
        prefix = low + "/"
        parents = (*FROZEN_DIRS, GUARD_DIR, LOCK_PATH.casefold(), *listed)
        return any(f.startswith(prefix) for f in parents)
    return False


# --------------------------------------------------------------------------- decisions (text)


def file_edit_reason(
    rel: str, version: str, branch: str, acr_doc_exists: bool
) -> str | None:
    """Reason to deny an edit of a FROZEN file, or None when allowed."""
    aid = acr_id(branch)
    if aid is None:
        return (
            f"{rel} is frozen at {version} (branch '{branch or 'detached'}' is not an ACR branch). "
            "To change it, open an ACR: `git switch -c acr/ACR-nnn-<slug>`, write "
            "blueprint/changes/ACR-nnn-<slug>.md (why, change, alternatives, impact, migration, "
            f"rollback), make the change, run `python -m melam.guard lock --version "
            f"{next_minor(version)}`, then open the PR. Roshan's merge approves it. "
            "Mark your WP blocked meanwhile."
        )
    if not acr_doc_exists:
        return (
            f"{rel} is frozen at {version}. Create the ACR doc first: "
            f"blueprint/changes/{aid}-<slug>.md (why, change, alternatives, impact, migration, "
            "rollback), then make the change."
        )
    return None


# --------------------------------------------------------------------------- shell analysis

REDIR = "\x00>"
_SEPARATORS = ";|&()`\n"
_WRAPPERS = frozenset({"sudo", "command", "env", "time", "exec", "nohup", "call", "start", "nice"})
_SHELLS = frozenset({"bash", "sh", "zsh", "dash", "pwsh", "powershell", "cmd"})
_SHELL_FLAGS = frozenset({"-c", "-lc", "-ic", "-command", "-c:", "/c", "/k", "-commandwithargs"})
_WRITE_ANY = frozenset(
    "tee rm mv del erase rmdir rd ren rename remove-item move-item set-content add-content "
    "out-file clear-content new-item rename-item truncate unlink".split()
)
_DESTRUCTIVE = frozenset(
    "rm mv del erase rmdir rd ren rename remove-item move-item rename-item unlink".split()
)
_COPY = frozenset({"cp", "copy", "copy-item", "xcopy"})
_HEREDOC = re.compile(r"(?<!<)<<(?!<)-?\s*(['\"]?)([A-Za-z_][\w-]*)\1")
_API_MERGE = re.compile(r"/pulls/\d+/merge\b|/merges\b")


@dataclass(frozen=True)
class PushFact:
    targets: tuple[str, ...]  # destination ref names (refs/heads/ and '+' stripped)
    implicit: bool  # no refspec given
    broad: bool  # --all / --mirror


@dataclass(frozen=True)
class ShellFacts:
    gh_pr_merge: bool = False
    git_merge: bool = False
    pushes: tuple[PushFact, ...] = ()
    write_targets: tuple[tuple[str, bool], ...] = ()  # (raw path, destructive)


def _strip_heredocs(command: str) -> str:
    out: list[str] = []
    delim: str | None = None
    for line in command.split("\n"):
        if delim is not None:
            if line.strip() == delim:
                delim = None
            continue
        out.append(line)
        m = _HEREDOC.search(line)
        if m:
            delim = m.group(2)
    return "\n".join(out)


def split_segments(command: str) -> list[list[str]]:
    """Quote-aware split into commands; unquoted `>`/`>>` become REDIR tokens."""
    segs: list[list[str]] = []
    cur: list[str] = []
    tok: list[str] = []
    in_tok = False
    quote = ""

    def flush() -> None:
        nonlocal in_tok
        if in_tok:
            cur.append("".join(tok))
            tok.clear()
            in_tok = False

    def end_seg() -> None:
        flush()
        if cur:
            segs.append(cur[:])
            cur.clear()

    i, n = 0, len(command)
    while i < n:
        ch = command[i]
        if quote:
            if ch == quote:
                quote = ""
            else:
                tok.append(ch)
        elif ch in "'\"":
            quote, in_tok = ch, True
        elif ch.isspace() and ch != "\n":
            flush()
        elif ch == ">":
            flush()
            if command[i + 1 : i + 2] == ">":
                i += 1
            cur.append(REDIR)
        elif ch == "<":
            flush()
        elif ch in _SEPARATORS:
            end_seg()
        else:
            tok.append(ch)
            in_tok = True
        i += 1
    end_seg()
    return segs


def _name(tok: str) -> str:
    base = re.split(r"[\\/]", tok)[-1].casefold()
    return base[:-4] if base.endswith(".exe") else base


def _head(tokens: list[str]) -> tuple[str, list[str]]:
    i, wrapped = 0, False
    while i < len(tokens):
        t = tokens[i]
        if re.match(r"^[A-Za-z_]\w*=", t):
            i += 1
        elif _name(t) in _WRAPPERS:
            i, wrapped = i + 1, True
        elif wrapped and t.startswith("-"):
            i += 1
        else:
            break
    return (_name(tokens[i]), tokens[i + 1 :]) if i < len(tokens) else ("", [])


def _git_sub(args: list[str]) -> tuple[str, list[str]]:
    i = 0
    while i < len(args):
        a = args[i]
        if a in ("-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path"):
            i += 2
        elif a.startswith("-"):
            i += 1
        else:
            return a, args[i + 1 :]
    return "", []


def _parse_push(rest: list[str]) -> PushFact:
    pos: list[str] = []
    broad = False
    i = 0
    while i < len(rest):
        a = rest[i]
        if a in ("--repo", "-o", "--push-option", "--receive-pack", "--exec"):
            i += 2
            continue
        if a in ("--all", "--mirror"):
            broad = True
        if not a.startswith("-"):
            pos.append(a)
        i += 1
    targets: list[str] = []
    for spec in pos[1:]:
        dst = spec.lstrip("+")
        dst = dst.split(":", 1)[1] if ":" in dst else dst
        targets.append(dst.removeprefix("refs/heads/"))
    return PushFact(tuple(targets), implicit=not pos[1:], broad=broad)


def push_hits_main(p: PushFact, branch: str) -> bool:
    if p.broad:
        return True
    if p.implicit:
        return branch == "main"
    for t in p.targets:
        if t == "main" or "*" in t:
            return True
        if t in ("HEAD", "@") and branch == "main":
            return True
    return False


def _path_args(args: list[str]) -> list[str]:
    out: list[str] = []
    for a in args:
        if a.startswith("of="):
            out.append(a[3:])
        elif a.startswith("-"):
            continue
        elif "," in a:
            out.extend(p for p in a.split(",") if p)
        else:
            out.append(a)
    return out


def _copy_dest(args: list[str]) -> list[str]:
    pos: list[str] = []
    i = 0
    while i < len(args):
        a, low = args[i], args[i].casefold()
        if low in ("-destination", "-dest", "-t", "--target-directory") and i + 1 < len(args):
            return [args[i + 1]]
        if low.startswith("--target-directory="):
            return [a.split("=", 1)[1]]
        if not a.startswith("-"):
            pos.append(a)
        i += 1
    return pos[-1:] if len(pos) >= 2 else []


class _Acc:
    def __init__(self) -> None:
        self.gh_pr_merge = False
        self.git_merge = False
        self.pushes: list[PushFact] = []
        self.writes: list[tuple[str, bool]] = []


def _segment(tokens: list[str], facts: _Acc, depth: int) -> None:
    writes = facts.writes
    plain: list[str] = []
    i = 0
    while i < len(tokens):
        if tokens[i] == REDIR:
            if i + 1 < len(tokens) and tokens[i + 1] != REDIR:
                writes.append((tokens[i + 1], False))
            i += 2
            continue
        plain.append(tokens[i])
        i += 1
    name, args = _head(plain)
    if name in _SHELLS and depth < 3:
        for j, a in enumerate(args):
            if a.casefold() in _SHELL_FLAGS and j + 1 < len(args):
                _analyse(" ".join(args[j + 1 :]), facts, depth + 1)
                break
    elif name == "git":
        sub, rest = _git_sub(args)
        if sub == "merge" and not {"--abort", "--quit"} & set(rest):
            facts.git_merge = True
        elif sub == "push":
            facts.pushes.append(_parse_push(rest))
        elif sub in ("rm", "mv"):
            writes.extend((p, True) for p in _path_args(rest))
    elif name == "gh":
        j = 0
        while j < len(args) and args[j].startswith("-"):
            j += 2 if args[j] in ("-R", "--repo", "--hostname") else 1
        if args[j : j + 2] == ["pr", "merge"]:
            facts.gh_pr_merge = True
        elif args[j : j + 1] == ["api"] and any(_API_MERGE.search(a) for a in args):
            facts.gh_pr_merge = True
    elif name in _WRITE_ANY:
        writes.extend((p, name in _DESTRUCTIVE) for p in _path_args(args))
    elif name in _COPY:
        writes.extend((p, False) for p in _copy_dest(args))
    elif name in ("sed", "perl") and any(
        (re.match(r"^-[A-Za-z]*i", a) and not a.startswith("--")) or a == "--in-place"
        for a in args
    ):
        writes.extend((p, False) for p in _path_args(args))
    elif name == "dd":
        writes.extend((a[3:], False) for a in args if a.startswith("of="))


def _analyse(command: str, facts: _Acc, depth: int) -> None:
    for seg in split_segments(_strip_heredocs(command)):
        _segment(seg, facts, depth)


def analyse_shell(command: str) -> ShellFacts:
    acc = _Acc()
    _analyse(command, acc, 0)
    return ShellFacts(acc.gh_pr_merge, acc.git_merge, tuple(acc.pushes), tuple(acc.writes))
