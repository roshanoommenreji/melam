"""`owns` path rules (K1 rule 4) and contract-file discovery. Pure; no git, no network."""

from __future__ import annotations

import re
from collections.abc import Iterable
from pathlib import Path

from .model import BlueprintError

_CONTRACT_FILE = re.compile(r"^(K\d+)-.+\.md$")
_DRIVE = re.compile(r"^[A-Za-z]:")


def norm_owns(entry: str) -> str:
    """Lower-cased POSIX form of an `owns` entry; a trailing `/` (a directory) is kept.

    Rejects backslashes, drive letters, a leading `/`, `..` segments and empty entries.
    """
    if not entry or not entry.strip():
        raise BlueprintError("an owns entry is empty")
    if "\\" in entry:
        raise BlueprintError(f"owns entry {entry!r} has a backslash; write a POSIX path")
    if _DRIVE.match(entry):
        raise BlueprintError(f"owns entry {entry!r} has a drive letter; use a repo-relative path")
    if entry.startswith("/"):
        raise BlueprintError(f"owns entry {entry!r} is absolute; use a repo-relative path")
    if ".." in entry.split("/"):
        raise BlueprintError(f"owns entry {entry!r} contains '..'")
    return entry.lower()


def owns_overlap(a: str, b: str) -> str | None:
    """The shorter normalised prefix when two entries overlap, else None.

    Two entries overlap when they are equal, or one is a directory (ends in `/`) that contains the
    other. `melam/cli.py` and `melam/cli.pyx` do not overlap.
    """
    na, nb = norm_owns(a), norm_owns(b)
    if na == nb:
        return na
    if na.endswith("/") and nb.startswith(na):
        return na
    if nb.endswith("/") and na.startswith(nb):
        return nb
    return None


def path_in_owns(path: str, owns: Iterable[str]) -> bool:
    """True when the repo-relative POSIX `path` is covered by an `owns` entry."""
    p = path.lower()
    for entry in owns:
        e = norm_owns(entry)
        if p == e or (e.endswith("/") and p.startswith(e)):
            return True
    return False


def contract_ids(root: Path) -> set[str]:
    """`K<n>` for each file `blueprint/contracts/K<n>-*.md` under `root`."""
    folder = root / "blueprint" / "contracts"
    if not folder.is_dir():
        return set()
    found = (_CONTRACT_FILE.match(p.name) for p in folder.iterdir())
    return {m.group(1) for m in found if m}


def find_project_root(start: Path) -> Path | None:
    """The nearest folder at or above `start` holding `melam.toml` or `blueprint/`."""
    here = start.resolve()
    for folder in (here, *here.parents):
        if (folder / "melam.toml").is_file() or (folder / "blueprint").is_dir():
            return folder
    return None
