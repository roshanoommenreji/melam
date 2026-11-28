"""Gather the facts for the resume brief from the folded events, the plan and git (no network)."""

from __future__ import annotations

import subprocess
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from melam.blueprint.model import BlueprintError, Work
from melam.blueprint.paths import contract_ids
from melam.blueprint.settings import load_settings
from melam.blueprint.work import load_work
from melam.events import DONE_STATES, Event, EventError, IdState, fold, read_events, state_map
from melam.events.model import parse_ts
from melam.plan import PlanError, compute_plan

DEFAULT_LANES = 4
LAST_MERGED = 5  # "done" with no previous brief
MAX_COMMITS = 5
NOTE_MAX = 200
COMMIT_MAX = 72
GIT_TIMEOUT = 15
_EPOCH = datetime.min.replace(tzinfo=UTC)
_RISK_RANK = {"low": 0, "high": 1}
_SIZE_RANK = {"S": 0, "M": 1, "L": 2}


@dataclass
class Facts:
    """Plain lists of short strings (each with its id), plus the footer data."""

    done: list[str] = field(default_factory=list)
    running: list[str] = field(default_factory=list)
    waiting: list[str] = field(default_factory=list)
    next_ready: list[str] = field(default_factory=list)
    blocked: list[str] = field(default_factory=list)
    branch: str = ""
    dirty_files: int = 0
    skipped_event_lines: int = 0
    since: datetime | None = None
    project: str = "Melam"
    generated: str = ""
    lanes_max: int = DEFAULT_LANES
    lanes_free: int = DEFAULT_LANES
    no_events: bool = False
    git_available: bool = True
    notes: list[str] = field(default_factory=list)


def _git(root: Path, *args: str) -> str | None:
    """Stdout of a read-only git command, or None when git is missing or the command fails."""
    try:
        done = subprocess.run(
            ["git", "--no-optional-locks", *args], cwd=root, capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=GIT_TIMEOUT, check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout if done.returncode == 0 else None


def _when(ts: str) -> datetime:
    return parse_ts(ts) or _EPOCH


def _ago(start: datetime, now: datetime) -> str:
    minutes = max(0, int((now - start).total_seconds() // 60))
    days, rest = divmod(minutes, 1440)
    hours, mins = divmod(rest, 60)
    if days:
        return f"{days}d{hours}h"
    if hours:
        return f"{hours}h{mins}m" if mins else f"{hours}h"
    return f"{mins}m"


def _ref(s: IdState) -> str:
    return s.ref or s.pr


def _one_line(text: str, limit: int) -> str:
    flat = " ".join(text.split())
    return flat if len(flat) <= limit else flat[: limit - 1] + "…"


def _ancestors(work: Work) -> dict[str, set[str]]:
    needs = {i.id: set(i.needs) for i in work.items()}
    out: dict[str, set[str]] = {}
    for start in needs:
        seen: set[str] = set()
        todo = list(needs[start])
        while todo:
            n = todo.pop()
            if n not in seen:
                seen.add(n)
                todo.extend(needs.get(n, ()))
        out[start] = seen
    return out


def merge_order(ids: list[str], work: Work | None) -> list[str]:
    """Dependency first, then lower risk, then smaller size, then id.

    A small local rule: WP-14's lane card may replace it later. Without a plan, by id.
    """
    if work is None:
        return sorted(ids)
    wps = {w.id: w for w in work.wps}
    up = _ancestors(work)

    def rank(i: str) -> tuple[int, int, str]:
        w = wps.get(i)
        if w is None:
            return (2, 3, i)
        return (_RISK_RANK.get(w.risk, 1), _SIZE_RANK.get(w.size, 2), i)

    remaining, out = sorted(ids), []
    while remaining:
        free = [i for i in remaining if not any(o in up.get(i, ()) for o in remaining if o != i)]
        pick = min(free or remaining, key=rank)  # `or remaining` only guards a cycle
        out.append(pick)
        remaining.remove(pick)
    return out


def _load_work(root: Path, facts: Facts) -> Work | None:
    try:
        return load_work(root / "blueprint" / "work.toml")
    except BlueprintError as err:
        facts.notes.append(f"plan unavailable: {err.message}")
        return None


def _load_settings(root: Path, facts: Facts) -> None:
    try:
        settings = load_settings(root / "melam.toml")
    except BlueprintError as err:
        facts.notes.append(f"melam.toml not usable, assuming {DEFAULT_LANES} lanes: {err.message}")
        return
    facts.project, facts.lanes_max = settings.name, settings.lanes_max


def _done(
    folded: dict[str, IdState], since: datetime | None, work: Work | None
) -> list[str]:
    wp_ids = {w.id for w in work.wps} if work is not None else None
    merged = [
        (_when(s.since), i, s) for i, s in folded.items()
        if s.state in ("merged", "done") and (wp_ids is None or i in wp_ids)
    ]
    merged.sort(key=lambda t: (t[0], t[1]))
    if since is None:
        merged = merged[-LAST_MERGED:]
    else:
        merged = [t for t in merged if t[0] > since]
    return [f"{i} {_ref(s)}".strip() for _, i, s in merged]


def _running(events: list[Event], folded: dict[str, IdState], now: datetime) -> list[str]:
    last_started = {e.id: e for e in events if e.event == "started"}
    out = []
    for i in sorted(i for i, s in folded.items() if s.state == "running"):
        e = last_started.get(i)
        who, begun = (e.by, e.ts) if e else (folded[i].by, folded[i].since)
        out.append(f"{i} {who} {_ago(_when(begun), now)}")
    return out


def _gates_waiting(work: Work, states: dict[str, str]) -> list[str]:
    known = {i.id for i in work.items()}
    return [
        f"gate {g.id}" for g in work.gates
        if states.get(g.id) != "passed"
        and all(states.get(n) in DONE_STATES for n in g.needs if n in known)
    ]


def _blocked(folded: dict[str, IdState]) -> list[str]:
    out = []
    for i in sorted(i for i, s in folded.items() if s.state == "blocked"):
        note = _one_line(folded[i].note, NOTE_MAX)
        out.append(f"{i}: {note}" if note else i)
    return out


def _git_facts(root: Path, since: datetime | None, facts: Facts) -> list[str]:
    branch = _git(root, "branch", "--show-current")
    if branch is None:
        facts.git_available = False
        return []
    facts.branch = branch.strip() or "(detached)"
    status = _git(root, "status", "--porcelain")
    facts.dirty_files = len([ln for ln in (status or "").splitlines() if ln.strip()])
    if since is None:
        return []
    log = _git(
        root, "log", f"--since={since.isoformat()}", "--no-merges", "-n", str(MAX_COMMITS),
        "--format=%h %s",
    )
    return [_one_line(ln, COMMIT_MAX) for ln in (log or "").splitlines() if ln.strip()]


def gather(root: Path, since: datetime | None, *, now: datetime | None = None) -> Facts:
    """Read `.melam/events.jsonl`, the blueprint and git under `root`. Never raises on bad input."""
    moment = (now or datetime.now().astimezone()).replace(microsecond=0)
    facts = Facts(since=since, generated=moment.isoformat())
    _load_settings(root, facts)
    work = _load_work(root, facts)
    events: list[Event] = []
    path = root / ".melam" / "events.jsonl"
    facts.no_events = not path.is_file()
    try:
        res = read_events(path)
        events, facts.skipped_event_lines = res.events, res.skipped
    except EventError as err:
        facts.notes.append(f"events unreadable: {err}")
        facts.no_events = True
    folded = fold(events)
    states = state_map(folded, [i.id for i in work.items()] if work else ())

    facts.done = _done(folded, since, work)
    facts.running = _running(events, folded, moment)
    facts.lanes_free = max(0, facts.lanes_max - len(facts.running))
    review = [i for i, s in folded.items() if s.state == "review"]
    facts.waiting = [f"merge {i} {_ref(folded[i])}".strip() for i in merge_order(review, work)]
    facts.waiting += [f"{i} open (red)" for i in sorted(i for i, s in folded.items()
                                                       if s.state == "open")]
    facts.blocked = _blocked(folded)
    if work is not None:
        facts.waiting += _gates_waiting(work, states)
        _next_ready(root, work, states, facts)
    facts.done += _git_facts(root, since, facts)
    return facts


def _next_ready(root: Path, work: Work, states: dict[str, str], facts: Facts) -> None:
    try:
        plan = compute_plan(work, contract_ids(root), states, lanes_max=facts.lanes_max)
    except PlanError as err:
        facts.notes.append(f"plan unavailable: {err}")
        return
    titles = {w.id: w.title for w in work.wps}
    ready = [i for i in plan.ready if i in titles and states.get(i, "todo") == "todo"]
    facts.next_ready = [f"{i} {_one_line(titles[i], 50)}" for i in ready[: facts.lanes_free]]
    hidden = len(ready) - len(facts.next_ready)
    if hidden:
        facts.next_ready.append(f"+{hidden} ready, no free lane")
