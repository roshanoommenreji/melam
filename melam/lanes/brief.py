"""Write a lane's brief (contract K4, C05 behaviour 2). Pure text: no code goes in a brief."""

from __future__ import annotations

import os
import re
from pathlib import Path

from melam.blueprint.model import Architecture, Work, WorkPackage

from .model import BriefError

LINE_CAP = 150
SLUG_CAP = 40
_CONTRACT_ID = re.compile(r"^K\d+$")
_TEST_LINE = re.compile(r"^[-*]\s+`(tests/[^`\s]+::[^`\s]+)`")

DOD = (
    "1. Every AC has its evidence in the PR body.",
    "2. Tests first; `uv run pytest`, `ruff check` and `mypy --strict` are green.",
    "3. Only files under Owns changed.",
    "4. An ADR only if a decision with real alternatives was made.",
)
DO_NOT = (
    "- edit outside Owns, edit generated files, or edit frozen files (open an ACR instead);",
    "- merge, push to main, or print secrets.",
)
NO_TESTS = "Name one test per acceptance criterion, then write them first."


def branch_name(wp: WorkPackage) -> str:
    """`wp/<WP-id>-<slug>`: the title lower-cased, runs of other characters to one `-`, trimmed
    of `-` at both ends, cut to 40 characters (K4), and trimmed again if the cut lands on a `-`."""
    slug = re.sub(r"[^a-z0-9]+", "-", wp.title.lower()).strip("-")[:SLUG_CAP].strip("-")
    return f"wp/{wp.id}-{slug}" if slug else f"wp/{wp.id}"


def _contract_ids(wp: WorkPackage) -> list[str]:
    ids: list[str] = []
    for cid in (*wp.contracts, *(n for n in wp.needs if _CONTRACT_ID.match(n))):
        if cid not in ids:
            ids.append(cid)
    return ids


def _contract_text(root: Path, cid: str) -> str:
    folder = root / "blueprint" / "contracts"
    found = sorted(folder.glob(f"{cid}-*.md")) if folder.is_dir() else []
    if not found:
        raise BriefError(f"contract {cid} has no file under blueprint/contracts/; cannot quote it")
    text = found[0].read_text(encoding="utf-8").replace("\r\n", "\n")
    return text if text.endswith("\n") else text + "\n"


def _definition(arch: Architecture, component: str) -> str:
    if not component:
        return ""
    for view in arch.views.values():
        for node in view.nodes:
            if node.sub == component:
                return node.definition
    return ""


def _lld_tests(root: Path, component: str) -> list[str]:
    """`tests/...::...` lines from the component LLD's `## Tests` section."""
    if not component:
        return []
    folder = root / "blueprint" / "components"
    found = sorted(folder.glob(f"{component}-*.md")) if folder.is_dir() else []
    if not found:
        return []
    names: list[str] = []
    inside = False
    for line in found[0].read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            inside = line[3:].strip().lower() == "tests"
        elif inside:
            m = _TEST_LINE.match(line.strip())
            if m:
                names.append(m.group(1))
    return names


def build_brief(
    wp: WorkPackage, work: Work, arch: Architecture, root: Path, coordinator: str
) -> str:
    """The whole K4 brief for `wp`. Raises BriefError for a missing contract or over 150 lines."""
    report_to = coordinator or os.environ.get("MELAM_COORDINATOR", "").strip() or "coordinator"
    cids = _contract_ids(wp)
    quoted = [(cid, _contract_text(root, cid)) for cid in cids]

    goal = [f"{wp.title}."]
    if wp.goal:
        goal.append(wp.goal)
    definition = _definition(arch, wp.component)
    if definition:
        goal.append(f"Component {wp.component}: {definition}")

    tests = list(wp.tests) or _lld_tests(root, wp.component)
    test_lines = [f"- {t}" for t in tests] or [NO_TESTS]

    head = [
        f"# Lane brief: {wp.id} — {wp.title}",
        "",
        "| Field | Value |",
        "|---|---|",
        f"| Branch | {branch_name(wp)} |",
        "| Owns | " + ", ".join(f"`{o}`" for o in wp.owns) + " |",
        "| Needs (all done) | " + (", ".join(wp.needs) or "none") + " |",
        "| Contracts | " + (", ".join(cids) + " (quoted below)" if cids else "none") + " |",
        f"| Size / risk | {wp.size} / {wp.risk} |",
        f"| Report to | {report_to}, by SendMessage |",
        "",
        "## Goal",
        " ".join(goal),
        "",
        "## Acceptance criteria (each needs evidence in the PR)",
        *(f"- [ ] AC{n} {text}" for n, text in enumerate(wp.ac, start=1)),
        "",
        "## Tests to write first",
        *test_lines,
        "",
        "## Contracts",
    ]
    tail = [
        "## Definition of Done (lean)",
        *DOD,
        "",
        "## Do not",
        *DO_NOT,
    ]
    counted = len(head) + len(tail) + (0 if quoted else 2)  # the quoted contracts do not count
    if counted > LINE_CAP:
        raise BriefError(
            f"the brief for {wp.id} is {counted} lines; the limit is {LINE_CAP}, contracts "
            "excluded. Shorten the acceptance criteria."
        )
    body: list[str] = []
    for _, text in quoted:
        body += [text.rstrip("\n"), ""]
    if not quoted:
        body = ["None.", ""]
    return "\n".join([*head, *body, *tail]) + "\n"


def write_brief(root: Path, wp_id: str, text: str) -> Path:
    """`.melam/briefs/<WP-id>.md`, UTF-8 with LF line ends."""
    path = root / ".melam" / "briefs" / f"{wp_id}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.replace("\r\n", "\n").encode("utf-8"))
    return path
