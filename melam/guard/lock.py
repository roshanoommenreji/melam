"""BASELINE.lock: read, write, hash, compare (contract K8)."""

from __future__ import annotations

import datetime
import hashlib
import os
import re
import tomllib
from collections.abc import Callable
from dataclasses import dataclass

from . import gitio, rules

_SHA_RE = re.compile(r"^sha256:[0-9a-f]{64}$")
_JUNK = frozenset({".DS_Store", "Thumbs.db", "desktop.ini"})


class LockError(Exception):
    """BASELINE.lock is malformed."""


@dataclass(frozen=True)
class Lock:
    version: str
    created: str
    files: dict[str, str]


@dataclass(frozen=True)
class Effective:
    ref: str  # "origin/main" or "main"
    lock: Lock


def hash_bytes(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()


def parse_lock(text: str) -> Lock:
    try:
        d = tomllib.loads(text)
    except tomllib.TOMLDecodeError as e:
        raise LockError(f"BASELINE.lock is not valid TOML ({e})") from e
    version, files = d.get("version"), d.get("files", {})
    if not isinstance(version, str) or rules.parse_version(version) is None:
        raise LockError("BASELINE.lock has no valid version (ARCH-<major>.<minor>)")
    if not isinstance(files, dict):
        raise LockError("BASELINE.lock [files] is not a table")
    for path, digest in files.items():
        if not isinstance(digest, str) or not _SHA_RE.match(digest):
            raise LockError(f"BASELINE.lock has a bad hash for {path}")
        if path.startswith("/") or "\\" in path or ".." in path.split("/"):
            raise LockError(f"BASELINE.lock has a bad path: {path}")
    return Lock(version, str(d.get("created", "")), dict(files))


def render_lock(version: str, created: str, files: dict[str, str]) -> str:
    lines = [f'version = "{version}"', f'created = "{created}"', "", "[files]"]
    lines += [f'"{p}" = "{h}"' for p, h in sorted(files.items())]
    return "\n".join(lines) + "\n"


def _bad_enforcement_entry(entry: object) -> str | None:
    """Why a `[guard].files` entry is refused (K5), or None. Mirrors C01's check, on purpose:
    the guard does not import `melam.blueprint`."""
    if not isinstance(entry, str) or not entry:
        return "must be a non-empty string"
    if "\\" in entry or entry.startswith("/") or re.match(r"^[A-Za-z]:", entry):
        return "must be a relative path with / separators"
    if ".." in entry.split("/"):
        return "must not contain .."
    if any(ch in entry for ch in "*?["):
        return "must not contain * ? ["
    if "://" in entry or "@" in entry:
        return "must not be an address"
    return None


def enforcement_files(root: str) -> tuple[str, ...]:
    """The project's enforcement files: `[guard].files` in melam.toml (K5), else the default.

    Only that one key is read; the rest of melam.toml is `melam check`'s business.
    """
    path = os.path.join(root, "melam.toml")
    try:
        with open(path, "rb") as fh:
            data = tomllib.load(fh)
    except FileNotFoundError:
        return rules.DEFAULT_ENFORCEMENT_FILES
    except (OSError, tomllib.TOMLDecodeError) as e:
        raise LockError(f"melam.toml cannot be read for [guard].files ({e})") from e
    table = data.get("guard")
    if table is None:
        return rules.DEFAULT_ENFORCEMENT_FILES
    if not isinstance(table, dict):
        raise LockError("melam.toml: 'guard' must be a table")
    for key in sorted(set(table) - {"files"}):
        raise LockError(f"melam.toml: unknown key 'guard.{key}'")
    files = table.get("files")
    if files is None:
        return rules.DEFAULT_ENFORCEMENT_FILES
    if not isinstance(files, list):
        raise LockError("melam.toml: 'guard.files' must be an array of paths")
    for entry in files:
        why = _bad_enforcement_entry(entry)
        if why is not None:
            raise LockError(f"melam.toml: 'guard.files' entry {entry!r} {why}")
    return tuple(files)


def frozen_files(root: str) -> list[str]:
    """Every frozen file on disk (the lock itself is never listed)."""
    out: list[str] = []
    for d in rules.FROZEN_DIRS:
        for dirpath, dirnames, names in os.walk(os.path.join(root, d.rstrip("/"))):
            dirnames[:] = [x for x in dirnames if x != "__pycache__"]
            for n in names:
                if n not in _JUNK:
                    rel = os.path.relpath(os.path.join(dirpath, n), root)
                    out.append(rel.replace(os.sep, "/"))
    guard = os.path.join(root, "melam", "guard")
    if os.path.isdir(guard):
        out += [f"melam/guard/{n}" for n in os.listdir(guard) if n.endswith(".py")]
    out += [f for f in enforcement_files(root) if os.path.isfile(os.path.join(root, f))]
    return sorted(set(out))


def build_files(root: str) -> dict[str, str]:
    files: dict[str, str] = {}
    for rel in frozen_files(root):
        with open(os.path.join(root, rel), "rb") as fh:
            files[rel] = hash_bytes(fh.read())
    return files


def write_lock(root: str, version: str, created: str | None = None) -> int:
    """Write blueprint/BASELINE.lock from the frozen set; return the file count."""
    files = build_files(root)
    text = render_lock(version, created or datetime.date.today().isoformat(), files)
    path = os.path.join(root, *rules.LOCK_PATH.split("/"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(text.encode("utf-8"))
    return len(files)


def read_tree_lock(root: str) -> Lock | None:
    path = os.path.join(root, *rules.LOCK_PATH.split("/"))
    if not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8") as fh:
        return parse_lock(fh.read())


def effective_ref(root: str) -> str | None:
    refs = gitio.existing_refs(root)
    if "refs/remotes/origin/main" in refs:
        return "origin/main"
    return "main" if "refs/heads/main" in refs else None


def effective_lock(root: str, ref: str | None = None) -> Effective | None:
    """The lock on origin/main, else main (or on `ref` when given); None when there is none."""
    ref = ref or effective_ref(root)
    if ref is None:
        return None
    blob = gitio.read_at(root, ref, rules.LOCK_PATH)
    if blob is None:
        return None
    return Effective(ref, parse_lock(blob.decode("utf-8", "replace")))


def hash_problems(lk: Lock, read: Callable[[str], bytes | None]) -> list[str]:
    out: list[str] = []
    for path, want in sorted(lk.files.items()):
        data = read(path)
        if data is None:
            out.append(f"{path} is listed in BASELINE.lock but missing")
        elif hash_bytes(data) != want:
            out.append(f"{path} does not match its hash in BASELINE.lock")
    return out


def tree_problems(root: str, lk: Lock) -> list[str]:
    def read(path: str) -> bytes | None:
        try:
            with open(os.path.join(root, path), "rb") as fh:
                return fh.read()
        except OSError:
            return None

    out = hash_problems(lk, read)
    listed = rules.frozen_index(lk.files)
    out += [
        f"{p} is frozen but not listed in BASELINE.lock"
        for p in frozen_files(root)
        if p.casefold() not in listed
    ]
    return out
