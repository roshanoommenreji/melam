from __future__ import annotations

from pathlib import Path

import pytest
from lanes_helpers import wp

from melam.lanes.adapters import launch_plan, rebase_plan
from melam.lanes.model import NotAvailable


def test_native_launch_plan_and_scion_not_available(tmp_path: Path) -> None:
    w = wp("WP-14", title="Lanes: briefs and cards")
    brief = tmp_path / ".melam" / "briefs" / "WP-14.md"
    brief.parent.mkdir(parents=True)
    brief.write_text("# Lane brief: WP-14\n", encoding="utf-8")

    plan = launch_plan("native", w, brief, tmp_path)
    assert plan.argv[:4] == ["claude", "--bg", "-n", "WP-14"]
    assert len(plan.argv) == 5  # options first, the prompt is the one positional argument
    assert brief.as_posix() in plan.argv[4] and "WP-14" in plan.argv[4]
    assert plan.branch == "wp/WP-14-lanes-briefs-and-cards"
    assert plan.cwd == (tmp_path / ".claude" / "worktrees" / "WP-14").as_posix()
    assert plan.setup == [["git", "worktree", "add", "-b", plan.branch, plan.cwd, "origin/main"]]
    spec = plan.agent_spec
    assert spec["isolation"] == "worktree" and spec["name"] == "WP-14"
    assert spec["prompt"] == plan.argv[4]

    projects = launch_plan("projects", w, brief, tmp_path)
    assert projects.argv == [] and projects.prompt == "# Lane brief: WP-14\n"

    with pytest.raises(NotAvailable, match="scion"):
        launch_plan("scion", w, brief, tmp_path)
    with pytest.raises(ValueError, match="executor"):
        launch_plan("carrier-pigeon", w, brief, tmp_path)


def test_rebase_plan_is_a_fetch_and_rebase_pair_per_branch(tmp_path: Path) -> None:
    plan = rebase_plan(["wp/WP-14-lanes", "wp/WP-15-brief"], tmp_path)
    w14 = (tmp_path / ".claude" / "worktrees" / "WP-14").as_posix()
    w15 = (tmp_path / ".claude" / "worktrees" / "WP-15").as_posix()
    assert plan == [
        ["git", "-C", w14, "fetch", "origin"],
        ["git", "-C", w14, "rebase", "origin/main"],
        ["git", "-C", w15, "fetch", "origin"],
        ["git", "-C", w15, "rebase", "origin/main"],
    ]
    assert rebase_plan([], tmp_path) == []
