# C02: plan — low-level design

LLD for ARCH-1.0. Free tier: changes through normal work packages. Built in Stage 2 (WP-10).

## Purpose

Turn the parsed `work.toml` into the K2 plan result: waves, critical path, width, `owns` conflicts,
the ready set and an ETA. Pure functions over C01 objects and a K3 state map. No file reads except
when writing `ROADMAP.md`. Output is deterministic.

## Owns

- Paths: `melam/plan/`, tests in `tests/plan/`.
- Provides K2. Uses K1 (C01 objects), the K3 fold (passed in as a state map), K5 (`lanes.max`, via the CLI).

## Interface

Modules: `waves.py`, `critical.py`, `conflicts.py`, `ready.py`, `eta.py`, `plan.py`, `roadmap.py`.

- `compute_plan(work: Work, contract_ids: set[str], states: Mapping[str, str] | None = None, lanes_max: int = 4, hours_per_size: Mapping[str, int] | None = None) -> Plan`: the whole K2 result.
- `compute_waves(work: Work, contract_ids: set[str]) -> list[Wave]`: Kahn layers, 1-based.
- `critical_path(work: Work, waves: list[Wave]) -> list[str]`.
- `find_conflicts(work: Work, waves: list[Wave]) -> list[Conflict]`.
- `ready_set(work: Work, waves: list[Wave], states: Mapping[str, str] | None) -> list[str]`.
- `estimate(work: Work, waves: list[Wave], lanes_max: int, hours_per_size: Mapping[str, int]) -> Eta`.
- `to_json(plan: Plan) -> str`: `json.dumps(..., indent=2, sort_keys=True) + "\n"`.
- `write_roadmap(path: Path, plan: Plan, work: Work, states: Mapping[str, str] | None) -> bool`: returns True if the file changed.
- `PlanError(Exception)`: a cycle or a missing id.

CLI served (K6, wired by C10): `melam plan [--json] [--lanes N] [--write]`.

## Behaviour

1. **Waves.** Nodes are WPs and gates. A `needs` entry that is a contract id adds no edge. Wave of a node = 1 + the highest wave among its WP/gate needs, or 1 if it has none. Compute by Kahn: repeatedly take every node whose needs are placed. Leftover nodes mean a cycle: raise `PlanError` naming them. Items in a wave sorted by id (plain string order). A gate that needs WPs gets its own later wave, and a WP that needs the gate is one wave after it, so a gate adds a layer.
2. **Critical path.** Weight: S=1, M=2, L=3, gate=0. Walk nodes in (wave, id) order. `best[n] = weight(n) + max(best[p])` over its WP/gate needs (0 if none). The predecessor is the need with the highest `best`; a tie goes to the lower id. The end node is the node with the highest `best`; a tie goes to the lower id (so a gate beats the WP before it, matching K2's example ending in `G1`). Follow predecessors back, then reverse, so the list runs start to end.
3. **Width.** The largest count of WPs (not gates) in one wave; 0 if there are none.
4. **Conflicts.** For each wave, for every pair of WPs `a < b` by id, compare each `owns` entry of `a` with each of `b` using C01's `owns_overlap` (case-insensitive, directory prefix rule). One record per pair, with `path` = the shorter prefix as authored; if a pair overlaps in several places take the lexicographically smallest path. Sorted by `(wave, a, b)`. Gates have no `owns`.
5. **Ready.** `states` comes from the K3 fold. Done = WP state `merged` or `done`, gate state `passed`. An item is ready when its own state is not done and every WP/gate need is done (contract needs are skipped). With `states=None` (no event log) ready = wave 1. Sorted by id. This is K2 read literally: a `running` WP also appears here, so C05 starts lanes only for items whose state is `todo`.
6. **ETA.** `hours_per_size` defaults to `{S:1, M:3, L:6}`. A caller with measured velocity passes its own map. Per wave: `ceil(sum(hours of its WPs) / min(lanes_max, WP count))`; a wave with no WPs costs 0. Total = sum of waves. `lanes_max` comes from `--lanes`, else `melam.toml` `[lanes] max`, else 4; it must be 1-8.
7. **JSON** has exactly the K2 keys: `version` (1), `waves`, `critical_path`, `width`, `conflicts`, `ready`, `eta` (`lanes_max`, `hours_per_size`, `wave_hours`, `total_hours`). No timestamps. Same input gives identical bytes.
8. **ROADMAP.md** (`--write`) is generated whole, never patched: title and "generated, do not edit" line; `## Waves` table (`| Wave | Items | Est. hours |`, each item as `WP-01 (S)`, plus `, <state>` when states are given); `## Critical path`; `## Width and conflicts`; `## Ready now`; `## ETA`. The Markdown text comes from C03's `roadmap_markdown(plan_json: dict, work_titles: dict[str, str], states)`; C02 imports C03 (C03 takes the plain K2 dict, so there is no cycle). The file is written to a temp file then renamed, and only if the text differs (a second run reports no change).

## Errors and fail modes

- Cycle or unknown id: one plain line, exit 1. A bad `--lanes` (not 1-8): exit 2. Missing `work.toml`: exit 2.
- Conflicts do not fail `melam plan` (they are printed under `conflicts`); `melam check` fails on them (K1 invariant 6).
- A state in `states` not in the K3 fold vocabulary is ignored as not-done. An id in `states` that is not in `work.toml` is ignored.

## Tests

- `tests/plan/test_waves.py::test_independent_wps_share_wave_one`
- `tests/plan/test_waves.py::test_gate_adds_layer`
- `tests/plan/test_waves.py::test_contract_need_adds_no_layer`
- `tests/plan/test_waves.py::test_cycle_raises_plan_error`
- `tests/plan/test_critical.py::test_weights_s1_m2_l3_gate0`
- `tests/plan/test_critical.py::test_tie_goes_to_lower_id_and_gate_ends_path`
- `tests/plan/test_conflicts.py::test_same_wave_prefix_overlap_reported_with_shorter_path`
- `tests/plan/test_conflicts.py::test_case_insensitive_and_different_waves_ignored`
- `tests/plan/test_ready.py::test_ready_from_fold_and_wave_one_without_log`
- `tests/plan/test_eta.py::test_wave_hours_ceil_divided_by_min_lanes_and_items`
- `tests/plan/test_json.py::test_output_is_byte_identical_and_has_k2_keys`
- `tests/plan/test_golden_roadmap.py::test_wave_table_matches_roadmap`: loads `blueprint/work.toml`, renders the `## Waves` section and compares it with the same section of the committed `ROADMAP.md`. A twin, `test_wave_table_matches_inception_fixture`, does the same with a frozen copy under `tests/plan/fixtures/inception/` so later scope changes do not break it. `test_write_twice_changes_nothing` covers idempotence.

## Reuse

- Stdlib only (`tomllib` through C01, `json`, `math`).
- The Stage 1 hand-derived ROADMAP and its checking script: port the script's expected values into the golden fixture, then retire it.
- The reference project's `scripts\tracking\dashboard.py` `read_roadmap` (line 104) is the reverse direction (parse a roadmap); do not port it.

## Open questions

- K2 does not say whether gates count in "items" for the ETA divisor. This LLD counts WPs only.
- K2 says measured velocity replaces the default hours but not how it is measured. C02 accepts any map; C09 owns the measuring.
- A `dropped` WP is not done, so it blocks its dependants. Should `dropped` count as satisfied?
