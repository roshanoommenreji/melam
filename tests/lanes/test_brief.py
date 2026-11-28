from __future__ import annotations

from pathlib import Path

import pytest
from lanes_helpers import arch_with, work_of, wp

from melam.lanes.brief import branch_name, build_brief, write_brief
from melam.lanes.model import BriefError

SECTIONS = [
    "## Goal",
    "## Acceptance criteria (each needs evidence in the PR)",
    "## Tests to write first",
    "## Contracts",
    "## Definition of Done (lean)",
    "## Do not",
]


def make_root(tmp_path: Path, contracts: dict[str, str], lld: str = "") -> Path:
    folder = tmp_path / "blueprint" / "contracts"
    folder.mkdir(parents=True)
    for cid, text in contracts.items():
        (folder / f"{cid}-name.md").write_text(text, encoding="utf-8")
    if lld:
        comp = tmp_path / "blueprint" / "components"
        comp.mkdir(parents=True)
        (comp / "C05-lanes.md").write_text(lld, encoding="utf-8")
    return tmp_path


def outside_contracts(text: str) -> str:
    head, _, rest = text.partition("## Contracts\n")
    tail = rest.rpartition("## Definition of Done (lean)")[2]  # K4 quotes that heading itself
    return head + "## Definition of Done (lean)" + tail


def test_brief_has_k4_sections_and_table(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("MELAM_COORDINATOR", raising=False)
    root = make_root(tmp_path, {"K3": "# K3\nbody three\n", "K4": "# K4\nbody four\n"})
    w = wp("WP-14", title="Lanes: briefs and cards", needs=("WP-10", "K4"), contracts=("K3",),
           owns=("melam/lanes/", "tests/lanes/"), size="L", risk="high", component="C05",
           goal="Make lanes real.")
    text = build_brief(w, work_of(w), arch_with(definition="Does lane things."), root, "")
    assert text.startswith("# Lane brief: WP-14 — Lanes: briefs and cards\n")
    for row in [
        "| Branch | wp/WP-14-lanes-briefs-and-cards |",
        "| Owns | `melam/lanes/`, `tests/lanes/` |",
        "| Needs (all done) | WP-10, K4 |",
        "| Contracts | K3, K4 (quoted below) |",
        "| Size / risk | L / high |",
        "| Report to | coordinator, by SendMessage |",
    ]:
        assert row in text, row
    positions = [text.index(s) for s in SECTIONS]
    assert positions == sorted(positions)
    assert "Does lane things." in text and "Make lanes real." in text
    assert "- [ ] AC1 first criterion" in text and "- [ ] AC2 second criterion" in text
    assert "1. Every AC has its evidence in the PR body." in text
    assert "merge, push to main, or print secrets" in text
    # no code in a brief, apart from the quoted contracts
    assert "```" not in outside_contracts(text)


def test_report_to_comes_from_the_environment(tmp_path: Path,
                                              monkeypatch: pytest.MonkeyPatch) -> None:
    root = make_root(tmp_path, {})
    w = wp("WP-14")
    monkeypatch.setenv("MELAM_COORDINATOR", "main-session")
    text = build_brief(w, work_of(w), arch_with(), root, "")
    assert "| Report to | main-session, by SendMessage |" in text
    explicit = build_brief(w, work_of(w), arch_with(), root, "boss")
    assert "| Report to | boss, by SendMessage |" in explicit


def test_contracts_quoted_verbatim_and_150_line_cap(tmp_path: Path) -> None:
    big = "# K9\n" + "\n".join(f"rule line {n}" for n in range(400)) + "\n```\ncode ok\n```\n"
    root = make_root(tmp_path, {"K3": big, "K4": "# K4\nfour\n"})
    w = wp("WP-14", contracts=("K3", "K4"))
    text = build_brief(w, work_of(w), arch_with(), root, "c")
    assert big in text and "# K4\nfour\n" in text  # verbatim, whole file
    # contracts are not counted: the brief is far over 150 lines in total yet accepted
    assert len(text.splitlines()) > 150
    assert len(outside_contracts(text).splitlines()) <= 150

    long_ac = tuple(f"criterion number {n}" for n in range(200))
    with pytest.raises(BriefError, match="150"):
        build_brief(wp("WP-14", ac=long_ac), work_of(w), arch_with(), root, "c")

    with pytest.raises(BriefError, match="K7"):
        build_brief(wp("WP-14", needs=("K7",)), work_of(w), arch_with(), root, "c")


def test_test_names_taken_from_component_lld(tmp_path: Path) -> None:
    lld = (
        "# C05\n\n## Behaviour\n\n- `tests/not/this.py::test_x` in the wrong section\n\n"
        "## Tests\n\n- `tests/lanes/test_select.py::test_one`\n"
        "- `tests/lanes/test_brief.py::test_two`\n- plain prose line\n\n## Reuse\n\n"
        "- `tests/also/not.py::test_y`\n"
    )
    root = make_root(tmp_path, {}, lld=lld)
    w = wp("WP-14", component="C05")
    text = build_brief(w, work_of(w), arch_with(), root, "c")
    tests = text.split("## Tests to write first\n")[1].split("\n## ")[0]
    assert "- tests/lanes/test_select.py::test_one" in tests
    assert "- tests/lanes/test_brief.py::test_two" in tests
    assert "not/this" not in tests and "also/not" not in tests
    # the WP's own `tests` win when it lists some
    own = wp("WP-14", component="C05", tests=("tests/x/test_a.py::test_own",))
    assert "- tests/x/test_a.py::test_own" in build_brief(own, work_of(own), arch_with(), root, "c")
    # with no component, one test per AC
    bare = build_brief(wp("WP-14"), work_of(wp("WP-14")), arch_with(), root, "c")
    assert "one test per acceptance criterion" in bare


def test_branch_name_follows_k4_slug_rule() -> None:
    assert branch_name(wp("WP-07", title="First Jira/Confluence push")) == (
        "wp/WP-07-first-jira-confluence-push")
    long = wp("WP-10", title="Plan engine: loader, wave calculator, ROADMAP and Mermaid render")
    name = branch_name(long)
    assert name == "wp/WP-10-plan-engine-loader-wave-calculator-roadm"
    assert len(name.removeprefix("wp/WP-10-")) == 40
    # a cut that lands on a dash is trimmed, and symbols collapse
    assert branch_name(wp("WP-11", title="  --A/B  ")) == "wp/WP-11-a-b"
    assert branch_name(wp("WP-12", title="x" * 39 + " yyyy")) == "wp/WP-12-" + "x" * 39


def test_write_brief_goes_to_dot_melam_briefs(tmp_path: Path) -> None:
    path = write_brief(tmp_path, "WP-14", "hello\n")
    assert path == tmp_path / ".melam" / "briefs" / "WP-14.md"
    assert path.read_text(encoding="utf-8") == "hello\n"
    assert b"\r" not in path.read_bytes()
