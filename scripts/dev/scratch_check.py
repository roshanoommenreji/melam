"""Stage 1 scratch check: work.toml (K1), the plan (K2), ROADMAP.md and the plan-layer graph (K7).

Replaced in Stage 2 by `melam check`, `melam plan --write` and `melam graph build` (WP-10, WP-13);
their golden test must reproduce the waves, critical path and width this script computes.
Standard library only.

    python scripts/dev/scratch_check.py           validate and print the plan
    python scripts/dev/scratch_check.py --write   also regenerate ROADMAP.md and .melam/graph.json
    python scripts/dev/scratch_check.py --check   exit 1 if ROADMAP.md is out of date
    python scripts/dev/scratch_check.py --json    print the K2 plan result
"""

from __future__ import annotations

import argparse
import json
import math
import re
import subprocess
import sys
import tomllib
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
WP_ID = re.compile(r"^WP-\d{2,3}$")
GATE_ID = re.compile(r"^G\d+$")
CONTRACT_ID = re.compile(r"^K\d+$")
WEIGHT = {"S": 1, "M": 2, "L": 3}
HOURS = {"S": 1, "M": 3, "L": 6}
FROZEN_ROOTS = (
    "blueprint/architecture/",
    "blueprint/contracts/",
    "melam/guard/",
    "blueprint/BASELINE.lock",
)
STATE_OF = {
    "started": "running", "unblocked": "running", "pr_opened": "review", "blocked": "blocked",
    "merged": "merged", "done": "done", "dropped": "dropped", "gate_passed": "passed",
}
DONE_STATES = {"merged", "done", "passed"}
STAGE_NAMES = {1: "Stage 1: Inception", 2: "Stage 2: Core", 3: "Stage 3: proven extras"}

Item = dict[str, Any]


def load(root: Path) -> tuple[dict[str, Any], dict[str, Item]]:
    data = tomllib.loads((root / "blueprint" / "work.toml").read_text(encoding="utf-8"))
    items: dict[str, Item] = {}
    errors: list[str] = []
    for kind in ("wp", "gate"):
        for raw in data.get(kind, []):
            item = dict(raw, kind=kind)
            if kind == "gate" and "kind" in raw:
                item["gate_kind"] = raw["kind"]  # e.g. "plan"; `kind` itself is wp/gate here
            if item.get("id") in items:
                errors.append(f"duplicate id {item.get('id')}")
            items[str(item.get("id"))] = item
    if errors:
        raise SystemExit("work.toml: " + "; ".join(errors))
    return dict(data.get("project", {})), items


def contracts(root: Path) -> dict[str, tuple[str, str]]:
    found: dict[str, tuple[str, str]] = {}
    for path in sorted((root / "blueprint" / "contracts").glob("K*-*.md")):
        cid = path.name.split("-", 1)[0]
        first = path.read_text(encoding="utf-8").splitlines()[0].lstrip("# ").strip()
        found[cid] = (path.relative_to(root).as_posix(), first)
    return found


def effective_lock_exists(root: Path) -> bool:
    for ref in ("origin/main", "main"):
        probe = subprocess.run(
            ["git", "-C", str(root), "cat-file", "-e", f"{ref}:blueprint/BASELINE.lock"],
            capture_output=True,
            check=False,
        )
        if probe.returncode == 0:
            return True
    return False


def overlaps(a: str, b: str) -> bool:
    """K1 rule 4: equal, or one is a directory (ends in /) that contains the other."""
    la, lb = a.lower(), b.lower()
    if la == lb:
        return True
    return (la.endswith("/") and lb.startswith(la)) or (lb.endswith("/") and la.startswith(lb))


def validate(items: dict[str, Item], known_contracts: dict[str, tuple[str, str]],
             frozen_active: bool) -> list[str]:
    errors: list[str] = []
    inception = _inception_wps(items)
    for iid, item in items.items():
        pattern = WP_ID if item["kind"] == "wp" else GATE_ID
        if not pattern.match(iid):
            errors.append(f"{iid}: id does not match {pattern.pattern}")
        for need in item.get("needs", []):
            if need not in items and not (CONTRACT_ID.match(need) and need in known_contracts):
                errors.append(f"{iid}: needs unknown {need}")
        if item["kind"] == "gate":
            for key in ("owns", "size", "risk", "ac"):
                if key in item:
                    errors.append(f"{iid}: a gate has no {key}")
            if item.get("kind") == "gate" and not item.get("needs"):
                errors.append(f"{iid}: a gate needs something")
            continue
        if item.get("size") not in WEIGHT:
            errors.append(f"{iid}: size must be S, M or L")
        if item.get("risk") not in ("low", "high"):
            errors.append(f"{iid}: risk must be low or high")
        if item.get("lane") not in ("subagent", "session", "main", "any"):
            errors.append(f"{iid}: lane must be subagent, session, main or any")
        if item.get("stage") not in (1, 2, 3):
            errors.append(f"{iid}: stage must be 1, 2 or 3")
        if not item.get("ac"):
            errors.append(f"{iid}: needs at least one acceptance criterion")
        for own in item.get("owns", []):
            if own.startswith("/") or ".." in own.split("/") or "\\" in own:
                errors.append(f"{iid}: owns entry {own!r} must be a relative POSIX path")
            if (frozen_active and iid not in inception
                    and any(overlaps(own, root) for root in FROZEN_ROOTS)):
                errors.append(f"{iid}: owns {own!r} overlaps a frozen path; use an ACR")
    return errors


def _inception_wps(items: dict[str, Item]) -> set[str]:
    """K1 rule 5's exception: every WP a `plan` gate needs, directly or through other WPs. They
    wrote the frozen files before the first lock, so they stay valid after it."""
    seen: set[str] = set()
    todo = [n for i in items.values() if i["kind"] == "gate" and i.get("gate_kind") == "plan"
            for n in i.get("needs", [])]
    while todo:
        n = todo.pop()
        if n in items and items[n]["kind"] == "wp" and n not in seen:
            seen.add(n)
            todo.extend(items[n].get("needs", []))
    return seen


def layers(items: dict[str, Item]) -> dict[str, int]:
    wave: dict[str, int] = {}
    visiting: set[str] = set()

    def place(iid: str) -> int:
        if iid in wave:
            return wave[iid]
        if iid in visiting:
            raise SystemExit(f"work.toml: cycle through {iid}")
        visiting.add(iid)
        deps = [n for n in items[iid].get("needs", []) if n in items]
        wave[iid] = 1 + max((place(n) for n in deps), default=0)
        visiting.discard(iid)
        return wave[iid]

    for iid in sorted(items):
        place(iid)
    return wave


def weight(item: Item) -> int:
    return 0 if item["kind"] == "gate" else WEIGHT[item["size"]]


def critical_path(items: dict[str, Item], wave: dict[str, int]) -> list[str]:
    best: dict[str, int] = {}
    prev: dict[str, str | None] = {}
    for iid in sorted(items, key=lambda i: (wave[i], i)):
        deps = sorted(n for n in items[iid].get("needs", []) if n in items)
        choice: str | None = None
        for dep in deps:  # sorted, so on a tie the lower id wins
            if choice is None or best[dep] > best[choice]:
                choice = dep
        best[iid] = weight(items[iid]) + (best[choice] if choice else 0)
        prev[iid] = choice
    end = min(items, key=lambda i: (-best[i], i))
    path = [end]
    while prev[path[-1]] is not None:
        path.append(str(prev[path[-1]]))
    return list(reversed(path))


def conflicts(items: dict[str, Item], wave: dict[str, int]) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    wps = sorted(i for i in items if items[i]["kind"] == "wp")
    for x, a in enumerate(wps):
        for b in wps[x + 1:]:
            if wave[a] != wave[b]:
                continue
            for pa in items[a].get("owns", []):
                for pb in items[b].get("owns", []):
                    if overlaps(pa, pb):
                        path = pa if len(pa) <= len(pb) else pb
                        found.append({"wave": wave[a], "a": a, "b": b, "path": path})
    return found


def fold_events(root: Path) -> tuple[dict[str, str], int]:
    state: dict[str, str] = {}
    skipped = 0
    path = root / ".melam" / "events.jsonl"
    if not path.exists():
        return state, 0
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            event = json.loads(line)
            new = STATE_OF.get(event["event"])
        except (json.JSONDecodeError, KeyError, TypeError):
            skipped += 1
            continue
        if new:
            state[str(event["id"])] = new
    return state, skipped


def plan(items: dict[str, Item], lanes_max: int, state: dict[str, str]) -> dict[str, Any]:
    wave = layers(items)
    waves: list[dict[str, Any]] = []
    wave_hours: list[int] = []
    for index in range(1, max(wave.values()) + 1):
        members = sorted(i for i in items if wave[i] == index)
        waves.append({"index": index, "items": members})
        work = [items[i] for i in members if items[i]["kind"] == "wp"]
        hours = sum(HOURS[w["size"]] for w in work)
        wave_hours.append(math.ceil(hours / min(lanes_max, len(work))) if work else 0)
    done = {i for i, s in state.items() if s in DONE_STATES}
    ready = sorted(  # K2 rule 5: state todo (no events yet) and every need done
        i for i in items
        if i not in state and all(n in done for n in items[i].get("needs", []) if n in items)
    )
    return {
        "version": 1,
        "waves": waves,
        "critical_path": critical_path(items, wave),
        "width": max(sum(1 for i in w["items"] if items[i]["kind"] == "wp") for w in waves),
        "conflicts": conflicts(items, wave),
        "ready": ready,
        "eta": {
            "lanes_max": lanes_max,
            "hours_per_size": HOURS,
            "wave_hours": wave_hours,
            "total_hours": sum(wave_hours),
        },
    }


def roadmap(project: dict[str, Any], items: dict[str, Item], result: dict[str, Any],
            state: dict[str, str]) -> str:
    wave = {i: w["index"] for w in result["waves"] for i in w["items"]}
    lines = [
        f"# {project.get('name', 'Project')} roadmap",
        "",
        "> **Generated** from `blueprint/work.toml` and `.melam/events.jsonl` by",
        "> `scripts/dev/scratch_check.py --write` (replaced by `melam plan --write` in WP-10).",
        "> Never edit by hand: change `work.toml` and regenerate. Waves are Kahn layers over",
        "> `needs`; the critical path is weighted S=1, M=2, L=3, gate=0 (contract K2).",
        "",
        f"- **Critical path:** {' → '.join(result['critical_path'])}",
        f"- **Width:** {result['width']} work packages at most in one wave",
        f"- **ETA:** {result['eta']['total_hours']} h of lane time with "
        f"{result['eta']['lanes_max']} lanes (S=1 h, M=3 h, L=6 h until velocity is measured)",
        f"- **Ready now:** {', '.join(result['ready']) or 'none'}",
        "",
    ]
    for stage in sorted({int(items[i].get("stage", 0)) for i in items if items[i]["kind"] == "wp"}):
        lines += [f"## {STAGE_NAMES.get(stage, f'Stage {stage}')}", ""]
        lines += ["| Wave | Item | Title | Needs | Size | Risk | Lane | State |",
                  "|---|---|---|---|---|---|---|---|"]
        stage_ids = [
            i for i in items
            if (items[i]["kind"] == "wp" and items[i].get("stage") == stage)
            or (items[i]["kind"] == "gate" and _gate_stage(i, items) == stage)
        ]
        for iid in sorted(stage_ids, key=lambda i: (wave[i], i)):
            item = items[iid]
            needs = ", ".join(item.get("needs", [])) or "—"
            if item["kind"] == "gate":
                lines.append(f"| {wave[iid]} | **{iid}** | {item['title']} | {needs} | gate | — "
                             f"| Roshan | {state.get(iid, 'todo')} |")
            else:
                lines.append(f"| {wave[iid]} | {iid} | {item['title']} | {needs} | {item['size']} "
                             f"| {item['risk']} | {item['lane']} | {state.get(iid, 'todo')} |")
        lines.append("")
    lines += [
        "## Stage 3: built only if picked at G2",
        "",
        "Designed in `docs/method.md` and the LLDs; each becomes work packages only when Roshan",
        "picks it at G2 from the pilot's numbers: knowledge-graph code, decisions, delivery and",
        "runtime layers with their queries; automated `melam adopt` plus a read-only Kaval",
        "discovery; the control-tower generator and canvas export; plugin packaging into",
        "`skill market`; Claude Code Projects as an executor; a Scion spike on a Linux host.",
        "",
    ]
    if result["conflicts"]:
        lines += ["## Conflicts", ""]
        lines += [f"- wave {c['wave']}: {c['a']} and {c['b']} both own `{c['path']}`"
                  for c in result["conflicts"]]
        lines.append("")
    return "\n".join(lines)


def _gate_stage(gid: str, items: dict[str, Item]) -> int:
    stages = [int(items[n].get("stage", 0)) for n in items[gid].get("needs", [])
              if n in items and items[n]["kind"] == "wp"]
    return max(stages, default=1)


def _line_of(text: str, needle: str) -> int:
    for number, line in enumerate(text.splitlines(), start=1):
        if needle in line:
            return number
    return 1


def graph(root: Path, project: dict[str, Any], items: dict[str, Item],
          known_contracts: dict[str, tuple[str, str]]) -> dict[str, Any]:
    work_text = (root / "blueprint" / "work.toml").read_text(encoding="utf-8")
    arch_path = root / "blueprint" / "architecture" / "architecture.toml"
    arch_text = arch_path.read_text(encoding="utf-8")
    arch = tomllib.loads(arch_text)
    nodes: dict[str, dict[str, Any]] = {}
    edges: dict[tuple[str, str, str], dict[str, Any]] = {}

    def node(nid: str, ntype: str, label: str, source: dict[str, Any]) -> None:
        nodes[nid] = {"id": nid, "type": ntype, "label": label, "layer": "plan",
                      "provenance": "authored", "confidence": 1.0, "source": source}

    def edge(a: str, b: str, etype: str, source: dict[str, Any], label: str = "",
             kind: str = "") -> None:
        record = {"from": a, "to": b, "type": etype, "provenance": "authored",
                  "confidence": 1.0, "source": source}
        if label:
            record["label"] = label
        if kind:
            record["kind"] = kind
        edges[(a, b, etype)] = record

    work_file = "blueprint/work.toml"
    arch_file = "blueprint/architecture/architecture.toml"
    for cid, (path, title) in known_contracts.items():
        node(cid, "contract", title, {"file": path, "line": 1})
    arch_ids: dict[str, str] = {}
    kind_type = {"actor": "actor", "store": "store", "external": "external",
                 "executor": "executor", "component": "component", "guard": "component"}
    for view, prefix in (("system", "sys:"), ("platform", "plat:")):
        for n in arch.get(view, {}).get("node", []):
            sub = str(n.get("sub", ""))
            is_component = re.fullmatch(r"C\d{2}", sub) is not None
            nid = sub if is_component else prefix + n["id"]
            arch_ids[f"{view}:{n['id']}"] = nid
            src = {"file": arch_file, "line": _line_of(arch_text, f'id = "{n["id"]}"')}
            node(nid, kind_type[n["kind"]], n["label"], src)
            for cid in n.get("provides", []):
                edge(nid, cid, "provides", src)
            for cid in n.get("uses", []):
                edge(nid, cid, "uses", src)
        for e in arch.get(view, {}).get("edge", []):
            a, b = arch_ids[f"{view}:{e['from']}"], arch_ids[f"{view}:{e['to']}"]
            edge(a, b, "flows_to", {"file": arch_file, "line": 1}, e["label"], e["kind"])
    for iid, item in items.items():
        src = {"file": work_file, "line": _line_of(work_text, f'id = "{iid}"')}
        node(iid, item["kind"], item["title"], src)
        for need in item.get("needs", []):
            edge(iid, need, "needs", src)
        for own in item.get("owns", []):
            pid = f"file:{own}"
            if pid not in nodes:
                node(pid, "path", own, src)
            edge(iid, pid, "owns", src)
        if item.get("component"):
            edge(iid, item["component"], "delivers", src)
    dangling = [k for k in edges if k[0] not in nodes or k[1] not in nodes]
    if dangling:
        raise SystemExit(f"graph: dangling edges {dangling[:5]}")
    return {
        "version": 1,
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "project": str(project.get("name", "")).lower(),
        "baseline": str(arch.get("meta", {}).get("baseline", "")),
        "nodes": [nodes[k] for k in sorted(nodes)],
        "edges": [edges[k] for k in sorted(edges)],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--write", action="store_true", help="regenerate ROADMAP.md and graph")
    parser.add_argument("--check", action="store_true", help="fail if ROADMAP.md is stale")
    parser.add_argument("--json", action="store_true", help="print the K2 plan result")
    args = parser.parse_args(argv)

    project, items = load(ROOT)
    known = contracts(ROOT)
    errors = validate(items, known, effective_lock_exists(ROOT))
    settings = tomllib.loads((ROOT / "melam.toml").read_text(encoding="utf-8"))
    lanes_max = int(settings.get("lanes", {}).get("max", 4))
    state, skipped = fold_events(ROOT)
    result = plan(items, lanes_max, state)
    errors += [f"wave {c['wave']}: {c['a']} and {c['b']} both own {c['path']}"
               for c in result["conflicts"]]
    if errors:
        for problem in errors:
            print(f"FAIL {problem}")
        return 1
    text = roadmap(project, items, result, state)
    if args.json:
        print(json.dumps(result, indent=2, sort_keys=True))
    else:
        print(f"OK {len(items)} items in {len(result['waves'])} waves; width {result['width']}; "
              f"critical path {' > '.join(result['critical_path'])}; "
              f"ETA {result['eta']['total_hours']} h; ready {', '.join(result['ready'])}"
              + (f"; skipped {skipped} malformed event lines" if skipped else ""))
    if args.check:
        current = (ROOT / "ROADMAP.md").read_text(encoding="utf-8").replace("\r\n", "\n")
        if current != text:
            print("FAIL ROADMAP.md is out of date: run scripts/dev/scratch_check.py --write")
            return 1
    if args.write:
        (ROOT / "ROADMAP.md").write_text(text, encoding="utf-8", newline="\n")
        state_dir = ROOT / ".melam"
        state_dir.mkdir(exist_ok=True)
        built = graph(ROOT, project, items, known)
        (state_dir / "graph.json").write_text(
            json.dumps(built, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
        print(f"wrote ROADMAP.md and .melam/graph.json ({len(built['nodes'])} nodes, "
              f"{len(built['edges'])} edges)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
