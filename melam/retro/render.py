"""Text (Markdown) and JSON output for `melam retro`. Same inputs give the same output."""

from __future__ import annotations

import json
from dataclasses import asdict

from .metrics import Metric

LABELS = {
    "prs_per_wp": "PRs per work package",
    "sync_points_per_wp": "Sync points per work package",
    "docs_only_commit_share": "Docs-only commits",
    "hand_edits_to_generated": "Hand edits to generated files",
    "baseline_changes_without_acr": "Baseline changes without an ACR",
    "lanes_busy": "Lanes busy on average",
    "median_merge_decision": "Median merge decision",
}


def _num(x: float) -> str:
    return f"{x:g}"


def _cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


def render_json(metrics: list[Metric], *, skipped: int = 0) -> str:
    body = {
        "version": 1,
        "skipped_event_lines": skipped,
        "metrics": [asdict(m) for m in metrics],
    }
    return json.dumps(body, indent=2, sort_keys=True)


def render_text(
    metrics: list[Metric],
    *,
    date: str = "",
    project: str = "",
    baseline: str = "",
    skipped: int = 0,
) -> str:
    """A Markdown report: header, one table row per metric, then a line per failed target."""
    lines = [f"# {project or 'Project'} retro, {date}".rstrip(", "), ""]
    meta = [f"Project: {project}", f"Baseline: {baseline}"] if project or baseline else []
    if skipped:
        meta.append(f"skipped {skipped} malformed event line(s)")
    if meta:
        lines += [" | ".join(meta), ""]
    lines += ["| Metric | Value | Target | n | Result | Note |", "|---|---|---|---|---|---|"]
    for m in metrics:
        sign = "<=" if m.direction == "max" else ">="
        value = "n/a" if m.value is None else f"{_num(m.value)} {m.unit}"
        result = "n/a" if m.passed is None else ("pass" if m.passed else "FAIL")
        lines.append(
            f"| {LABELS.get(m.id, m.id)} | {value} | {sign} {_num(m.target)} {m.unit} "
            f"| {m.n} | {result} | {_cell(m.note)} |"
        )
    lines.append("")
    failed = [m for m in metrics if m.passed is False]
    for m in failed:
        sign = "<=" if m.direction == "max" else ">="
        lines.append(f"- {m.id}: {_num(m.value or 0)} {m.unit}, target {sign} {_num(m.target)}")
    if not failed:
        lines.append("All measured targets met.")
    return "\n".join(lines) + "\n"
