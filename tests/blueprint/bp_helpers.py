"""Builders for small work.toml files (unique module name: importlib mode shares sys.modules)."""

from __future__ import annotations

HEADER = '[project]\nkey = "TST"\nname = "Test"\n'


def wp_block(
    wid: str,
    *,
    needs: str = "[]",
    owns: str = '["src/a/"]',
    extra: str = "",
    ac: str = '["it works"]',
) -> str:
    return (
        f'\n[[wp]]\nid = "{wid}"\ntitle = "Title {wid}"\nstage = 2\nneeds = {needs}\n'
        f'owns = {owns}\nsize = "S"\nrisk = "low"\nlane = "any"\nac = {ac}\n{extra}'
    )


def gate_block(gid: str, *, needs: str, kind: str = "checkpoint", extra: str = "") -> str:
    head = f'\n[[gate]]\nid = "{gid}"\ntitle = "Gate {gid}"\nkind = "{kind}"\n'
    return head + f"needs = {needs}\n{extra}"
