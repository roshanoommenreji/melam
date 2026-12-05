"""The seven pilot metrics (docs/method.md "Metrics and targets"), from events and git."""

from __future__ import annotations

import json
import re
import statistics
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Literal

from melam.blueprint.settings import load_settings
from melam.events import Event, fold, read_events
from melam.events.model import id_kind, parse_ts

from . import gitfacts, regen

SITTING_GAP = timedelta(minutes=15)  # K3: merges at most 15 minutes apart are one sitting
MIN_GAPS = 3
EVENTS_FILE = Path(".melam") / "events.jsonl"
_NON_LANE = ("coordinator", "roshan", "melam")
_ENDS_BUSY = ("pr_opened", "done", "merged", "dropped")
_WP_BRANCH = re.compile(r"^wp/WP-\d{2,3}-")
_DOC_PREFIXES = ("docs/", "blueprint/changes/")


@dataclass(frozen=True)
class Metric:
    id: str
    value: float | None
    unit: str
    target: float
    direction: Literal["max", "min"]
    n: int
    passed: bool | None
    note: str


@dataclass
class Context:
    root: Path
    now: datetime
    events: list[Event]
    skipped: int = 0


def build_context(root: Path, now: datetime) -> Context:
    res = read_events(root / EVENTS_FILE)
    return Context(root=root, now=now, events=res.events, skipped=res.skipped)


def _metric(
    id: str,
    value: float | None,
    unit: str,
    target: float,
    direction: Literal["max", "min"],
    n: int,
    note: str = "",
) -> Metric:
    if value is None:
        return Metric(id, None, unit, target, direction, n, None, note)
    value = round(value, 2)
    ok = value <= target if direction == "max" else value >= target
    return Metric(id, value, unit, target, direction, n, ok, note)


# ------------------------------------------------------------------ event helpers


def _timeline(events: list[Event]) -> list[tuple[datetime, Event]]:
    """Events with a usable `ts`, by time (ties keep file order)."""
    out = [(t, e) for e in events if (t := parse_ts(e.ts)) is not None]
    return sorted(out, key=lambda pair: pair[0])


def _wp_events(events: list[Event]) -> dict[str, list[Event]]:
    by_wp: dict[str, list[Event]] = {}
    for e in events:
        if id_kind(e.id) == "wp":
            by_wp.setdefault(e.id, []).append(e)
    return by_wp


def _minutes(delta: timedelta) -> float:
    return delta.total_seconds() / 60


# ------------------------------------------------------------------ 1. PRs per WP


def gh_pr_heads(root: Path) -> list[str] | None:
    """Head branch of every PR GitHub knows, or None when `gh` is absent or fails."""
    try:
        p = subprocess.run(
            ["gh", "pr", "list", "--state", "all", "--limit", "500",
             "--json", "number,headRefName"],
            cwd=root, capture_output=True, text=True, timeout=20, check=False,
            stdin=subprocess.DEVNULL,
        )
        if p.returncode != 0:
            return None
        return [str(item["headRefName"]) for item in json.loads(p.stdout)]
    except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired):
        return None


def prs_per_wp(ctx: Context) -> Metric:
    folded = fold(ctx.events)
    counts = {
        wp: sum(e.event == "pr_opened" for e in evs)
        for wp, evs in _wp_events(ctx.events).items()
        if folded.get(wp) is None or folded[wp].state != "dropped"
    }
    counts = {wp: c for wp, c in counts.items() if c > 0}
    heads = gh_pr_heads(ctx.root)
    if heads is None:
        note = "gh unavailable; not cross-checked against GitHub"
    else:
        on_github = sum(bool(_WP_BRANCH.match(h)) for h in heads)
        opened = sum(e.event == "pr_opened" for e in ctx.events if id_kind(e.id) == "wp")
        note = (
            f"gh counts match ({on_github} PRs)"
            if on_github == opened
            else f"gh counts differ: {on_github} PRs on wp/ branches vs {opened} pr_opened events"
        )
    value = sum(counts.values()) / len(counts) if counts else None
    return _metric("prs_per_wp", value, "PRs", 1.2, "max", len(counts), note)


# ------------------------------------------------------------------ 2. sync points per WP


def sync_points_per_wp(ctx: Context) -> Metric:
    """Hand-offs where a person acted: events not written by the WP's own lane, plus blocks."""
    folded = fold(ctx.events)
    points = [
        sum(1 for e in evs if e.by in _NON_LANE or e.event == "blocked")
        for wp, evs in _wp_events(ctx.events).items()
        if wp in folded and folded[wp].state in ("merged", "done")
    ]
    value = sum(points) / len(points) if points else None
    return _metric("sync_points_per_wp", value, "points", 4.0, "max", len(points))


# ------------------------------------------------------------------ 3. docs-only commits


def is_doc_path(path: str) -> bool:
    return path.lower().endswith(".md") or path == "ROADMAP.md" or path.startswith(_DOC_PREFIXES)


def docs_only_commit_share(ctx: Context) -> Metric:
    start = gitfacts.first_lock_commit(ctx.root)
    if start is None:
        return _metric("docs_only_commit_share", None, "%", 10.0, "max", 0,
                       "Construction has not started: no BASELINE.lock on main yet")
    commits = [c for c in gitfacts.commits_since(ctx.root, start) if c.files]
    docs = sum(all(is_doc_path(f) for f in c.files) for c in commits)
    value = 100 * docs / len(commits) if commits else None
    return _metric("docs_only_commit_share", value, "%", 10.0, "max", len(commits),
                   f"{docs} of {len(commits)} non-merge commits after the first lock")


# ------------------------------------------------------------------ 4. hand edits


def _opted_out(root: Path) -> tuple[str, ...]:
    """`[retro].generated_files` (K5): files the project maintains by hand on purpose."""
    toml = root / "melam.toml"
    try:
        return load_settings(toml).retro_generated_files if toml.is_file() else ()
    except Exception:  # a broken melam.toml is reported by `melam check`, not here
        return ()


def hand_edits_to_generated(ctx: Context) -> Metric:
    candidates = [] if gitfacts.file_at_head(ctx.root, regen.ROADMAP) is None else [regen.ROADMAP]
    candidates += [f for f in gitfacts.generated_header_files(ctx.root) if f not in candidates]
    skip = {f.lower() for f in _opted_out(ctx.root)}
    candidates = [f for f in candidates if f.lower() not in skip]
    edited: list[str] = []
    unverified: list[str] = []
    checked = 0
    for rel in candidates:
        fresh = regen.regenerate(ctx.root, rel)
        if fresh is None:
            unverified.append(rel)
            continue
        checked += 1
        committed = gitfacts.file_at_head(ctx.root, rel) or ""
        if regen.normalize(rel, committed) != regen.normalize(rel, fresh):
            edited.append(rel)
    notes = []
    if edited:
        notes.append("differs from its regeneration: " + ", ".join(edited))
    if unverified:
        notes.append("no regenerator, not checked: " + ", ".join(unverified))
    if candidates and not checked:
        return _metric("hand_edits_to_generated", None, "files", 0.0, "max", 0, "; ".join(notes))
    return _metric("hand_edits_to_generated", float(len(edited)), "files", 0.0, "max", checked,
                   "; ".join(notes))


# ------------------------------------------------------------------ 5. baseline without ACR


def baseline_changes_without_acr(ctx: Context) -> Metric:
    history = gitfacts.lock_history(ctx.root)
    if not history:
        return _metric("baseline_changes_without_acr", None, "commits", 0.0, "max", 0,
                       "BASELINE.lock has never been committed")
    later = history[1:]  # the first lock is the baseline's birth, approved by G1
    bad = [
        c for c in later
        if not any(f.startswith("blueprint/changes/ACR-") and f.endswith(".md") for f in c.files)
    ]
    note = "without an ACR doc: " + ", ".join(c.sha[:7] for c in bad) if bad else ""
    return _metric("baseline_changes_without_acr", float(len(bad)), "commits", 0.0, "max",
                   len(later), note)


# ------------------------------------------------------------------ 6. lanes busy


def lanes_busy(ctx: Context) -> Metric:
    """Time-weighted mean of busy lanes between the first `started` and the last `merged`."""
    line = _timeline(ctx.events)
    merged = [t for t, e in line if e.event == "merged"]
    starts: dict[str, datetime] = {}
    for t, e in line:
        if e.event == "started" and id_kind(e.id) == "wp":
            starts.setdefault(e.id, t)
    if not starts or not merged:
        return _metric("lanes_busy", None, "lanes", 2.0, "min", len(starts),
                       "needs at least one started and one merged event")
    ws, we = min(starts.values()), max(merged)
    if we <= ws:
        return _metric("lanes_busy", None, "lanes", 2.0, "min", len(starts),
                       "the last merge is not after the first start")
    busy = timedelta()
    for wp, began in starts.items():
        end = next(
            (t for t, e in line if e.id == wp and e.event in _ENDS_BUSY and t >= began), ctx.now
        )
        lo, hi = max(began, ws), min(end, we)
        if hi > lo:
            busy += hi - lo
    return _metric("lanes_busy", busy / (we - ws), "lanes", 2.0, "min", len(starts))


# ------------------------------------------------------------------ 7. merge decisions


def _review_wait(line: list[tuple[datetime, Event]]) -> float | None:
    opened: dict[str, datetime] = {}
    waits: list[float] = []
    for t, e in line:
        if e.event == "pr_opened":
            opened.setdefault(e.id, t)
        elif e.event == "merged" and e.id in opened:
            waits.append(_minutes(t - opened.pop(e.id)))
    return statistics.median(waits) if waits else None


def median_merge_decision(ctx: Context) -> Metric:
    """Gaps between consecutive merges by roshan inside one sitting (K3); proxy for a decision."""
    line = _timeline(ctx.events)
    merges = [t for t, e in line if e.event == "merged" and e.by == "roshan"]
    others = sum(1 for _, e in line if e.event == "merged" and e.by != "roshan")
    gaps = [
        _minutes(b - a) for a, b in zip(merges, merges[1:], strict=False) if b - a <= SITTING_GAP
    ]
    notes = []
    if others:
        notes.append(f"{others} merged event(s) not recorded by roshan are ignored")
    wait = _review_wait(line)
    if wait is not None:
        notes.append(f"median review wait {round(wait, 1):g} min (information only)")
    if len(gaps) < MIN_GAPS:
        notes.insert(0, f"needs at least {MIN_GAPS} gaps in one sitting; found {len(gaps)}")
        return _metric("median_merge_decision", None, "min", 2.0, "max", len(gaps),
                       "; ".join(notes))
    return _metric("median_merge_decision", statistics.median(gaps), "min", 2.0, "max",
                   len(gaps), "; ".join(notes))


# ------------------------------------------------------------------ all of them

ALL: tuple[Callable[[Context], Metric], ...] = (
    prs_per_wp,
    sync_points_per_wp,
    docs_only_commit_share,
    hand_edits_to_generated,
    baseline_changes_without_acr,
    lanes_busy,
    median_merge_decision,
)


def compute_all(ctx: Context) -> list[Metric]:
    return [fn(ctx) for fn in ALL]


def compute(root: Path, now: datetime) -> list[Metric]:
    """The seven metrics, in the fixed order of the method."""
    return compute_all(build_context(root, now))
