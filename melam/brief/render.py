"""Render the facts as a resume brief of at most 30 lines. Pure: same facts, same text."""

from __future__ import annotations

from .facts import Facts

MAX_LINES = 30
ITEM_CAP = 6  # item lines per section, the "+N more" line included
# Sections give up lines in this order when the whole brief would not fit.
_SHRINK_ORDER = ("done", "next", "running", "blocked", "waiting")


def _flat(text: str) -> str:
    return " ".join(text.split())


def _lanes(n: int) -> str:
    return f"{n} lane" if n == 1 else f"{n} lanes"


def _sections(f: Facts) -> list[tuple[str, str, list[str]]]:
    """(key, heading, items) in display order."""
    done = "Done since last brief" if f.since else f"Done (last {5} merged)"
    ready = f"Next ready ({_lanes(f.lanes_free)} free)"
    if f.no_events:
        return [("next", ready, f.next_ready)]
    return [
        ("done", done, f.done),
        ("running", f"Running ({len(f.running)} of {_lanes(f.lanes_max)})", f.running),
        ("waiting", "Waiting on Roshan", f.waiting),
        ("next", ready, f.next_ready),
        ("blocked", "Blocked", f.blocked),
    ]


def _footer(f: Facts) -> list[str]:
    out = []
    if f.skipped_event_lines:
        out.append(f"{f.skipped_event_lines} malformed event lines skipped (melam status)")
    if not f.git_available:
        out.append("git unavailable: branch, uncommitted files and commits left out")
    return out + [_flat(n) for n in f.notes]


def _shown(items: list[str], cap: int) -> list[str]:
    if len(items) <= cap:
        return items
    keep = max(cap - 1, 0)
    return [*items[:keep], f"+{len(items) - keep} more (melam status)"]


def render_brief(facts: Facts, max_lines: int = MAX_LINES) -> str:
    title = f"# {facts.project} resume brief"
    if facts.git_available:
        n = facts.dirty_files
        title += f" — branch {facts.branch}, {n} uncommitted file{'' if n == 1 else 's'}"
    head = [f"<!-- generated {facts.generated} -->", title]
    sections = _sections(facts)
    notice = ["No events yet (record state with melam event)."] if facts.no_events else []
    foot = _footer(facts)

    budget = max_lines - len(head) - len(notice) - len(foot) - len(sections)
    caps = {key: ITEM_CAP for key, _, _ in sections}
    sizes = {key: len(items) for key, _, items in sections}
    while sum(min(sizes[k], c) for k, c in caps.items()) > budget:
        # Shrink the least important section that still has lines to give up.
        victim = next(
            (k for k in _SHRINK_ORDER if k in caps and caps[k] > 1 and sizes[k] >= caps[k]), None
        )
        if victim is None:
            break
        caps[victim] -= 1

    lines = [*head, *notice]
    for key, heading, items in sections:
        flat = [_flat(i) for i in items]
        if not flat:
            lines.append(f"{heading}: none")
            continue
        lines.append(f"{heading}:")
        lines += [f"  - {i}" for i in _shown(flat, caps[key])]
    lines += foot
    return "\n".join(lines[:max_lines]) + "\n"
