"""What the mirrors should look like, computed from the repo alone (no network).

Reads `melam.toml` (K5), `blueprint/work.toml` (K1), `.melam/events.jsonl` (K3) and the
Markdown sources, and turns them into page specs and Jira issue specs.
"""

from __future__ import annotations

import json
import re
import tomllib
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from . import adf
from .baseline import Baseline
from .errors import MirrorConfigError, MirrorError

CONTRACT_ID = re.compile(r"^K\d+$")
STAGE_NAMES = {1: "Inception", 2: "Core", 3: "Extend"}
DONE_STATES = {"merged", "done"}

# K3 fold rules: the event that sets each state (`ready` and the ACR events are not WP states).
_EVENT_STATE = {
    "started": "running",
    "unblocked": "running",
    "pr_opened": "review",
    "blocked": "blocked",
    "merged": "merged",
    "done": "done",
    "dropped": "dropped",
    "gate_passed": "passed",
}


@dataclass(frozen=True)
class Config:
    jira_project: str
    confluence_space: str
    project_name: str


@dataclass(frozen=True)
class Item:
    """A work package or a gate (a gate has no stage, owns, size, risk or ac)."""

    id: str
    title: str
    needs: list[str]
    is_gate: bool
    kind: str = ""
    stage: int = 0
    owns: list[str] = field(default_factory=list)
    size: str = ""
    risk: str = ""
    lane: str = ""
    ac: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class Work:
    key: str
    name: str
    items: list[Item]


def _read_toml(path: Path, what: str) -> dict[str, Any]:
    try:
        with path.open("rb") as fh:
            return tomllib.load(fh)
    except FileNotFoundError:
        raise MirrorConfigError(f"{what} not found at {path}.") from None
    except (tomllib.TOMLDecodeError, OSError) as exc:
        raise MirrorConfigError(f"{what} could not be read: {exc}") from None


def load_config(repo: Path) -> Config:
    data = _read_toml(repo / "melam.toml", "melam.toml")
    mirrors = data.get("mirrors", {})
    try:
        return Config(
            jira_project=str(mirrors["jira_project"]),
            confluence_space=str(mirrors["confluence_space"]),
            project_name=str(data.get("project", {}).get("name", "Melam")),
        )
    except KeyError as exc:
        raise MirrorConfigError(f"melam.toml [mirrors] is missing {exc.args[0]}.") from None


def load_work(repo: Path) -> Work:
    data = _read_toml(repo / "blueprint" / "work.toml", "blueprint/work.toml")
    items: list[Item] = []
    try:
        for g in data.get("gate", []):
            items.append(
                Item(
                    id=str(g["id"]),
                    title=str(g["title"]),
                    needs=[str(x) for x in g.get("needs", [])],
                    is_gate=True,
                    kind=str(g.get("kind", "")),
                )
            )
        for w in data.get("wp", []):
            items.append(
                Item(
                    id=str(w["id"]),
                    title=str(w["title"]),
                    needs=[str(x) for x in w.get("needs", [])],
                    is_gate=False,
                    stage=int(w["stage"]),
                    owns=[str(x) for x in w.get("owns", [])],
                    size=str(w.get("size", "")),
                    risk=str(w.get("risk", "")),
                    lane=str(w.get("lane", "")),
                    ac=[str(x) for x in w.get("ac", [])],
                )
            )
    except (KeyError, ValueError, TypeError) as exc:
        raise MirrorConfigError(f"blueprint/work.toml has a bad entry ({exc!r}).") from None
    project = data.get("project", {})
    return Work(str(project.get("key", "")), str(project.get("name", "")), items)


def compute_waves(work: Work) -> dict[str, int]:
    """Kahn layers over `needs`: one more than the highest wave among the needs. A contract id
    adds no layer; a gate does (K2 rule 1)."""
    by_id = {i.id: i for i in work.items}
    waves: dict[str, int] = {}
    visiting: list[str] = []

    def wave(item_id: str) -> int:
        if item_id in waves:
            return waves[item_id]
        if item_id in visiting:
            raise MirrorError(
                "work.toml has a cycle in needs: " + " -> ".join([*visiting, item_id]) + "."
            )
        visiting.append(item_id)
        layer = 1
        for need in by_id[item_id].needs:
            if need in by_id:
                layer = max(layer, wave(need) + 1)
            elif not CONTRACT_ID.match(need):
                raise MirrorError(f"work.toml: {item_id} needs {need}, which does not exist.")
        visiting.pop()
        waves[item_id] = layer
        return layer

    for item in work.items:
        wave(item.id)
    return waves


def fold_events(path: Path) -> tuple[dict[str, str], int]:
    """The state of each id from `.melam/events.jsonl`, and how many bad lines were skipped."""
    states: dict[str, str] = {}
    skipped = 0
    try:
        raw = path.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        return states, 0
    except (OSError, UnicodeDecodeError):
        raise MirrorConfigError(f"Could not read {path}.") from None
    for line in raw.splitlines():
        if not line.strip():
            continue
        try:
            ev = json.loads(line)
            ident, kind = ev["id"], ev["event"]
            if not isinstance(ident, str) or not isinstance(kind, str):
                raise TypeError
        except (json.JSONDecodeError, KeyError, TypeError):
            skipped += 1
            continue
        if kind in _EVENT_STATE:
            states[ident] = _EVENT_STATE[kind]
    return states, skipped


# ---- Confluence pages -------------------------------------------------------------------


@dataclass(frozen=True)
class PageSpec:
    title: str
    parent: str | None  # a title; None means the space's homepage
    source: str | None  # repo-relative path, None for a generated page
    body: adf.Node | None  # None: the source file is missing, the page is skipped
    home: bool = False
    restrict: bool = False  # an approved baseline page: edits are the owner's only
    via_child: str | None = None  # title of a child that finds this page when its title moved


def _first_heading(md: str) -> str | None:
    for line in adf.strip_front_matter(md).split("\n"):
        m = re.match(r"^#\s+(.*?)\s*#*\s*$", line)
        if m:
            return re.sub(r"[`*_]", "", m.group(1)).strip() or None
        if line.strip():
            return None
    return None


def _without_title(md: str) -> str:
    lines = adf.strip_front_matter(md).split("\n")
    for n, line in enumerate(lines):
        if line.strip():
            return "\n".join(lines[n + 1 :]) if re.match(r"^#\s", line) else "\n".join(lines[n:])
    return ""


def _read(repo: Path, rel: str) -> str | None:
    try:
        return (repo / rel).read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        return None
    except (OSError, UnicodeDecodeError):
        raise MirrorConfigError(f"Could not read {rel}.") from None


def approved_banner(baseline: Baseline) -> adf.Node:
    """The panel at the top of every baseline page: the version and who approved it (the merge)."""
    record = f"merge {baseline.commit} on {baseline.date}: {baseline.subject}"
    return {
        "type": "panel",
        "attrs": {"panelType": "success"},
        "content": [
            adf.paragraph(
                adf.text("Approved", [{"type": "strong"}]),
                adf.text(f" · {baseline.version} · approval record: {record}"),
            ),
            adf.paragraph(
                adf.text(
                    f"Frozen on {baseline.ref}. This page is generated from the repo: change it "
                    "through an ACR. Only the owner can edit it here."
                )
            ),
        ],
    }


def page_specs(repo: Path, work: Work, baseline: Baseline | None = None) -> list[PageSpec]:
    """Every Confluence page. With an approved `baseline` (the effective lock) the baseline pages
    are titled with its version, carry the Approved banner and are restricted to the owner."""
    specs: list[PageSpec] = []

    def from_file(title: str, rel: str, parent: str | None) -> None:
        text = _read(repo, rel)
        body = adf.md_to_adf(_without_title(text)) if text is not None else None
        specs.append(PageSpec(title, parent, rel, body))

    def generated(title: str, parent: str | None, md: str, *, home: bool = False) -> None:
        specs.append(PageSpec(title, parent, None, adf.md_to_adf(md), home))

    readme = _read(repo, "README.md")
    if readme is not None:
        specs.append(
            PageSpec("Melam", None, "README.md", adf.md_to_adf(_without_title(readme)), True)
        )
    else:
        stages: dict[int, int] = {}
        for it in work.items:
            if not it.is_gate:
                stages[it.stage] = stages.get(it.stage, 0) + 1
        lines = [
            "Melam is an architecture-first, parallel build system for Claude Code. This space "
            "is generated from the repository: change the repo, not the pages.",
            "",
            "## Work",
            "",
            *[
                f"- Stage {n} ({STAGE_NAMES.get(n, '')}): {count} work packages"
                for n, count in sorted(stages.items())
            ],
            f"- {sum(1 for i in work.items if i.is_gate)} gates",
        ]
        generated("Melam", None, "\n".join(lines), home=True)

    from_file("Method", "docs/method.md", None)
    from_file("Kaval retrospective", "docs/retro/2026-11-23-kaval-retrospective.md", None)

    arch = (
        f"Architecture baseline {baseline.version}"
        if baseline
        else "Architecture baseline ARCH-1.0 (proposed)"
    )

    def collect(spec_fn: Callable[[], None]) -> list[PageSpec]:
        before = len(specs)
        spec_fn()
        made = specs[before:]
        del specs[before:]
        return made

    def arch_children() -> None:
        from_file("System architecture", "blueprint/architecture/system.md", arch)
        from_file("Platform architecture", "blueprint/architecture/platform.md", arch)
        from_file("DevOps architecture", "blueprint/architecture/devops.md", arch)
        for f in sorted((repo / "blueprint" / "contracts").glob("K*.md"), key=_contract_order):
            rel = f.relative_to(repo).as_posix()
            text = _read(repo, rel) or ""
            title = _first_heading(text) or f.stem.split("-")[0]
            from_file(title, rel, arch)

    children = collect(arch_children)
    present = [c.title for c in children if c.body is not None]
    index = "\n".join(f"- {t}" for t in present) or "- (none yet)"
    if baseline:
        status = f"Status: approved. {baseline.version} is the frozen baseline."
    else:
        status = (
            "Status: proposed. ARCH-1.0 is not the approved baseline until the Inception PR is "
            "merged."
        )
    generated(arch, None, f"{status}\n\n## Pages\n\n{index}\n")
    if baseline:
        banner = approved_banner(baseline)

        def freeze(spec: PageSpec) -> PageSpec:
            body = spec.body
            if body is not None:
                body = {**body, "content": [banner, *body["content"]]}
            return replace(spec, body=body, restrict=True)

        head = freeze(specs.pop())
        specs.append(replace(head, via_child="System architecture"))
        children = [freeze(c) for c in children]
    specs.extend(children)

    lld = "Low-level design"

    def lld_children() -> None:
        for f in sorted((repo / "blueprint" / "components").glob("C*.md")):
            rel = f.relative_to(repo).as_posix()
            title = _first_heading(_read(repo, rel) or "") or f.stem
            from_file(title, rel, lld)

    comps = collect(lld_children)
    index = "\n".join(f"- {c.title}" for c in comps) or "- (none yet)"
    generated(lld, None, f"One page per component.\n\n## Pages\n\n{index}\n")
    specs.extend(comps)
    return specs


def _contract_order(path: Path) -> int:
    m = re.match(r"K(\d+)", path.name)
    return int(m.group(1)) if m else 0


# ---- Jira issues ------------------------------------------------------------------------


@dataclass(frozen=True)
class IssueSpec:
    id: str  # "WP-07", "G1" or "stage-1"
    kind: str  # Epic | Story | Task
    summary: str
    labels: list[str]
    description: adf.Node | None
    parent_id: str | None
    needs: list[str]  # ids of WPs and gates only (contracts are not issues)
    done: bool


def epic_id(stage: int) -> str:
    return f"stage-{stage}"


def _para(label: str, value: str) -> adf.Node:
    return adf.paragraph(adf.text(label + " ", [{"type": "strong"}]), adf.text(value))


def issue_specs(work: Work, waves: dict[str, int], states: dict[str, str]) -> list[IssueSpec]:
    ids = {i.id for i in work.items}
    by_id = {i.id: i for i in work.items}

    def stage_of(item: Item, seen: frozenset[str] = frozenset()) -> int:
        """A WP's own stage; a gate's is the highest stage among the WPs it needs (K1 rule 7)."""
        if not item.is_gate:
            return item.stage
        stages = [
            stage_of(by_id[n], seen | {item.id}) for n in item.needs if n in by_id and n not in seen
        ]
        return max(stages, default=0)

    specs: list[IssueSpec] = []
    for stage in sorted({i.stage for i in work.items if not i.is_gate}):
        eid = epic_id(stage)
        name = STAGE_NAMES.get(stage)
        summary = f"Stage {stage} — {name}" if name else f"Stage {stage}"
        specs.append(IssueSpec(eid, "Epic", summary, [f"melam-{eid}"], None, None, [], False))
    for item in sorted(work.items, key=lambda i: (waves[i.id], i.id)):
        needs = [n for n in item.needs if n in ids]
        label = f"melam-{item.id.lower()}"
        needs_text = ", ".join(item.needs) or "none"
        if item.is_gate:
            content = [
                _para("Gate:", f"{item.title} ({item.kind})"),
                _para("Needs:", needs_text),
            ]
            specs.append(
                IssueSpec(
                    item.id,
                    "Task",
                    f"{item.id} {item.title}",
                    ["gate", label],
                    adf.doc(content),
                    epic_id(stage_of(item)) if stage_of(item) else None,
                    needs,
                    states.get(item.id) == "passed",
                )
            )
            continue
        content = [
            _para("Goal:", item.title),
            adf.paragraph(
                adf.text("Owns: ", [{"type": "strong"}]),
                *_joined_code(item.owns),
            ),
            _para("Needs:", needs_text),
            _para(
                "Plan:",
                f"stage {item.stage}, wave {waves[item.id]}, size {item.size}, "
                f"risk {item.risk}, lane {item.lane}",
            ),
            adf.heading(3, "Acceptance criteria"),
            adf.task_list(item.ac, seed=item.id),
        ]
        labels = [
            label,
            f"wave-{waves[item.id]}",
            f"size-{item.size.lower()}",
            f"risk-{item.risk.lower()}",
        ]
        specs.append(
            IssueSpec(
                item.id,
                "Story",
                f"{item.id} {item.title}",
                labels,
                adf.doc(content),
                epic_id(item.stage),
                needs,
                states.get(item.id) in DONE_STATES,
            )
        )
    return specs


def _joined_code(paths: list[str]) -> list[adf.Node]:
    if not paths:
        return [adf.text("none")]
    out: list[adf.Node] = []
    for n, p in enumerate(paths):
        if n:
            out.append(adf.text(", "))
        out.append(adf.text(p, [{"type": "code"}]))
    return out
