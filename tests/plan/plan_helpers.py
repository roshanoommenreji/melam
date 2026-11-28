"""Build `Work` objects directly (unique module name: importlib mode shares sys.modules)."""

from __future__ import annotations

from melam.blueprint.model import Gate, Project, Work, WorkPackage


def wp(
    wid: str,
    needs: list[str] | None = None,
    owns: list[str] | None = None,
    size: str = "S",
) -> WorkPackage:
    return WorkPackage(
        id=wid, title=f"Title {wid}", stage=2, needs=tuple(needs or ()),
        owns=tuple(owns if owns is not None else [f"src/{wid.lower()}/"]),
        size=size, risk="low", lane="any", ac=("ok",),  # type: ignore[arg-type]
    )


def gate(gid: str, needs: list[str], kind: str = "checkpoint") -> Gate:
    return Gate(id=gid, title=f"Gate {gid}", kind=kind, needs=tuple(needs))


def work(*items: WorkPackage | Gate) -> Work:
    return Work(
        project=Project(key="TST", name="Test"),
        gates=tuple(i for i in items if isinstance(i, Gate)),
        wps=tuple(i for i in items if isinstance(i, WorkPackage)),
    )

CONTRACTS = {f"K{n}" for n in range(1, 9)}
