from __future__ import annotations

from pathlib import Path

from render_helpers import NEEDS, SIZES, TITLES, sample_plan

from melam.blueprint.arch import load_architecture
from melam.render.markdown import roadmap_markdown
from melam.render.mermaid import arch_mermaid, flow_mermaid, plan_mermaid


def test_two_runs_are_byte_identical(repo_root: Path) -> None:
    real = load_architecture(repo_root / "blueprint" / "architecture" / "architecture.toml")

    def render() -> list[str]:
        return [
            roadmap_markdown(sample_plan(), TITLES, SIZES, {"WP-01": "done"}),
            plan_mermaid(sample_plan(), TITLES, NEEDS),
            arch_mermaid(real, "system"),
            arch_mermaid(real, "platform"),
            *(flow_mermaid(f) for f in real.flows),
        ]

    first, second = render(), render()
    assert first == second
    assert all(t.endswith("\n") and "\r" not in t for t in first)
