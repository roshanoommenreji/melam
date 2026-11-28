"""The append-only log: one writer at a time (lock file), readers that never fail."""

from __future__ import annotations

import json
import os
import time
from dataclasses import asdict, dataclass
from pathlib import Path

from .model import Event, EventError, LockTimeout, event_from_obj, validate_event

RETRY_SECONDS = 0.05


@dataclass(frozen=True)
class ReadResult:
    events: list[Event]
    skipped: int


def lock_path(path: Path) -> Path:
    return path.with_name("events.lock")


def _take_lock(lock: Path, timeout: float) -> None:
    """Create `lock` exclusively (portable: no fcntl or msvcrt). Retry every 50 ms."""
    deadline = time.monotonic() + timeout
    denied = False
    while True:
        try:
            os.close(os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
            return
        except FileExistsError:
            denied = False
        except PermissionError:
            denied = True  # on Windows also a lock another process is deleting right now
        except OSError as e:
            raise EventError(f"cannot create {lock.as_posix()}: {e.strerror or 'error'}") from e
        if time.monotonic() >= deadline:
            if denied and not lock.exists():
                raise EventError(f"cannot create {lock.as_posix()}: permission denied")
            raise LockTimeout(
                f"could not take {lock.as_posix()} in {timeout:g} s; another melam process may be "
                "writing. Delete that file only if no melam process is running."
            )
        time.sleep(RETRY_SECONDS)


def append_event(path: Path, e: Event, *, timeout: float = 5.0) -> None:
    """Validate, take the lock, append one whole line. Never rewrites or deletes a line."""
    problems = validate_event(e)
    if problems:
        raise EventError("; ".join(problems))
    line = (json.dumps(asdict(e), ensure_ascii=False) + "\n").encode("utf-8")
    lock = lock_path(path)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
    except OSError as err:
        raise EventError(f"cannot create {path.parent.as_posix()}: {err.strerror}") from err
    _take_lock(lock, timeout)
    try:
        with path.open("ab+") as fh:
            fh.seek(0, os.SEEK_END)
            if fh.tell() > 0:
                fh.seek(-1, os.SEEK_END)
                if fh.read(1) != b"\n":  # a crashed writer left a partial line: fence it off
                    line = b"\n" + line
            fh.write(line)  # one write, so a line is never split
            fh.flush()
            os.fsync(fh.fileno())
    except OSError as err:
        raise EventError(f"cannot write {path.as_posix()}: {err.strerror or 'error'}") from err
    finally:
        try:
            lock.unlink()
        except OSError:
            pass


def read_events(path: Path) -> ReadResult:
    """Every well-formed event in file order, and how many lines were skipped. No lock taken."""
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        return ReadResult([], 0)
    except OSError as err:
        raise EventError(f"cannot read {path.as_posix()}: {err.strerror or 'error'}") from err
    events: list[Event] = []
    skipped = 0
    for chunk in raw.split(b"\n"):
        chunk = chunk.removesuffix(b"\r")
        if not chunk.strip():
            continue
        try:
            event = event_from_obj(json.loads(chunk.decode("utf-8")))
        except (UnicodeDecodeError, ValueError):
            event = None
        if event is None:
            skipped += 1
        else:
            events.append(event)
    return ReadResult(events, skipped)
