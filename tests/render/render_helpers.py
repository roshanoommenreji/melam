"""Sample plans (unique module name: importlib mode shares sys.modules)."""

from __future__ import annotations

from typing import Any

from melam.blueprint.model import Gate, Project, Work, WorkPackage
from melam.plan.plan import compute_plan

TITLES = {"WP-01": "First", "WP-02": "Second", "WP-03": "Third", "G1": "Gate one"}
SIZES = {"WP-01": "S", "WP-02": "L", "WP-03": "M"}
NEEDS = {"WP-01": [], "WP-02": ["WP-01", "K1"], "WP-03": ["WP-01"], "G1": ["WP-02", "WP-03"]}


def _wp(wid: str, needs: list[str], size: str) -> WorkPackage:
    return WorkPackage(
        id=wid, title=TITLES[wid], stage=2, needs=tuple(needs), owns=(f"src/{wid}/",),
        size=size, risk="low", lane="any", ac=("ok",),  # type: ignore[arg-type]
    )


def sample_work() -> Work:
    return Work(
        project=Project(key="TST", name="Test"),
        gates=(Gate(id="G1", title="Gate one", kind="checkpoint", needs=("WP-02", "WP-03")),),
        wps=(_wp("WP-01", [], "S"), _wp("WP-02", ["WP-01", "K1"], "L"),
             _wp("WP-03", ["WP-01"], "M")),
    )


def sample_plan() -> dict[str, Any]:
    return compute_plan(sample_work(), {"K1"}, lanes_max=4).to_dict()
