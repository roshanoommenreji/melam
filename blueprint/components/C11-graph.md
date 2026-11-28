# C11: graph — low-level design

> LLD for ARCH-1.0. Free tier: changes through normal work packages. Built in Stage 1 (plan layer, built by the scratch check in WP-06) and Stage 3 (code, decisions, delivery and runtime layers and the six queries, only if picked at G2).

## Purpose

C11 builds `.melam/graph.json` (K7), a map of the plan, the code, the decisions, the delivery and the runtime, with where each link came from. It answers six questions so Claude asks the graph instead of re-reading files. The graph is generated, gitignored and can always be rebuilt.

## Owns and contracts

- Owns `melam/graph/` (architecture.toml). Tests in `tests/graph/`, granted by the WP's `owns`.
- Provides K7. Reads K1 (through C01's loaders), K3 (state) and the contract files. Stage 3 also reads git, ADR, spec and ACR docs, `.melam/jira-map.json` and release records.

## Interface

Modules under `melam/graph/`:

- `model.py`: `Node`, `Edge`, `Graph` (dataclasses); `Graph.to_json(generated_at: str) -> str` (sorted, indent 2, K7 rule 5); `Graph.validate() -> list[str]` (K7 rule 2: edges reference nodes, no duplicate `(from, to, type)`).
- `plan_layer.py` (Stage 1): `build_plan_layer(root: Path) -> Graph`
- `code_layer.py` (Stage 3): `build_code_layer(root: Path, graph: Graph) -> None`, with `python_imports(path: Path) -> list[tuple[str, int]]` and `ts_imports(path: Path) -> list[tuple[str, int]]`
- `cochange.py` (Stage 3): `co_changes(root: Path, *, max_commits: int = 500, max_files: int = 30) -> list[CoChange]`
- `decisions.py`, `delivery.py`, `runtime.py` (Stage 3): each `add_layer(root: Path, graph: Graph) -> None`
- `build.py`: `build(root: Path, layers: set[str]) -> Graph`, `write(root: Path, graph: Graph) -> Path` (writes `.melam/graph.json`)
- `query.py` (Stage 3): `impact(g: Graph, node: str) -> ImpactResult`, `ready(g: Graph, state: dict[str, str]) -> list[str]`, `conflicts(g: Graph, wave: int) -> list[Conflict]`, `coverage(g: Graph) -> CoverageResult`, `why(g: Graph, node: str) -> list[str]`, `drift(g: Graph, root: Path) -> list[Finding]`
- `cli.py`: `run(args: argparse.Namespace) -> int` serves `melam graph build|impact|ready|conflicts|coverage|why|drift` (K6). Stage 1 entry: `python -m melam.graph build`.

## Behaviour

**Build the plan layer (Stage 1).**
1. Load `work.toml` and `architecture.toml` with the C01 loaders (a plain `tomllib` read until C01 exists). Find each authored item's line by scanning the raw file for its `id = "..."`, because `tomllib` gives no lines.
2. Nodes:
   - `wp` and `gate` from `work.toml`, ids as-is.
   - `contract` for each `blueprint/contracts/K<n>-*.md`, id `K<n>`, label from its first heading, line 1.
   - `component` for each architecture node with `sub = "C<nn>"` (a `guard` kind is a component too), id `C07`. The twin node id (`c07-mirrors`) is mapped to it, so no second node is made.
   - Every other `system` node gets `sys:<id>` and every `platform` node `plat:<id>`, typed by kind: `actor`, `store`, `external` or `executor`.
   - `path`: one node per distinct `owns` prefix of a WP or component, id `file:<posix path>` (a prefix keeps its trailing `/`).
3. Edges, all `authored`, confidence 1.0, with a `{file, line}` source:
   - `needs`: WP or gate to the WP, gate or contract in its `needs`.
   - `provides` and `uses`: component to contract, from `provides` and `uses`.
   - `owns`: WP or component to its `path` node.
   - `delivers`: WP to its `component`, when the WP names one.
   - `uses`: WP to each contract in its `contracts` list.
   - `flows_to`: each system or platform edge, between the mapped ids, with its `label`. The edge's `kind` (data, control, write) is not carried. Two edges with the same ends merge, labels joined with `; `.
4. `Graph.validate()` runs; any message makes the build exit 1 with one line each. Output is sorted, so two builds differ only in `generated_at`. No `requirement` nodes are built in Stage 1 (no source for them yet).

**Later layers (Stage 3).**
- **Code.** Source roots are the component `owns` prefixes. Each `.py` file becomes a `module` node `file:<path>`; each file under `tests/` or named `test_*.py` or `*.test.ts` is a `test`. Python imports come from `ast` (absolute and relative, resolved to project files; stdlib and third party are ignored): `imports`, derived, confidence 1.0, source `{file, line}`. TS and JS imports use a regex over `import ... from '...'`, `require('...')` and `export ... from`, resolved to files by trying the usual extensions: derived, confidence 0.9. `implemented_by`: a component to each module under its `owns` (derived, 1.0).
- **Co-change.** From `git log --no-merges --name-only` over the last 500 commits, skipping commits that touch more than 30 files. For files a and b: `score = both / (a_only + b_only + both)`. Keep a pair if `both >= 3` and `score >= 0.3`. One `co_changes_with` edge per pair (ids in sorted order), derived, confidence `round(score, 2)`, source `{"key": "git:<both>"}`.
- **Requirements and tests.** Requirement rows come from spec tables; a comment line `covers: ID, ID` (after `#`, `//`, `--`, `;`, `*` or `<!--`) in a test file gives `proved_by` from the requirement to the test, authored, 1.0. This follows the reference project's `spec_coverage.py`.
- **Decisions.** ADRs (`docs/adr/*.md`), specs, ACR docs (`blueprint/changes/ACR-*.md`) and the baseline (`ARCH-x.y` from the lock) become `adr`, `spec`, `acr` and `baseline` nodes. Edges: `supersedes` (from a "Supersedes" line), `affects` (an ACR's Affects table), `approved_in` (an ACR to the baseline it creates), `about` (a doc to the node ids it names, derived, 0.6).
- **Delivery.** From `.melam/jira-map.json` and K3 `ref` values, with no network: `issue` nodes `jira:<KEY-n>`, `pr` nodes `pr:<n>`, `page` nodes for mirrored Confluence pages. Edges: `mirrored_as` (WP to issue or page), `merged_in` (WP to PR).
- **Runtime.** `environment` nodes from `devops.environment`, `release` nodes from release records, and `runs` edges (executor or component to environment).

**The six queries.** They read the graph and, for state, the K3 fold.
1. `impact <node>`: everything that would be affected if the node changed. Walk from the node over these edges, in the direction shown: `needs`, `uses`, `imports` and `delivers` backwards (the needer is affected by the needed); `provides` forwards; `implemented_by`, `proved_by` and `co_changes_with` both ways. Derived edges under confidence 0.5 are skipped. A file path is first mapped to its module or `path` node. The result lists components, contracts, WPs (with state; a WP in `running` or `review` is a lane to pause), modules and tests, each with the weakest confidence on its path.
2. `ready`: WPs and gates not done whose `needs` are all done (WP `merged` or `done`, gate `passed`, a contract file present). It must equal K2's `ready`.
3. `conflicts <wave>`: for the WPs of that K2 wave, (a) pairs whose `owns` overlap (K1 rule 4), and (b) pairs where a module under one's `owns` has a `co_changes_with` edge (0.3 or more) to a module under the other's, with the three strongest file pairs. Without the code layer only (a) is reported.
4. `coverage`: requirements with no `proved_by` edge, and modules under no component's `owns` ("no owner"). Always exit 0; the lists are the answer.
5. `why <node>`: the decisions behind a node: `adr`, `spec`, `acr` and `baseline` nodes linked by `about`, `affects`, `approved_in` or `supersedes` (followed through a supersedes chain, newest first), and for a WP its issue and PR.
6. `drift`: where docs and code disagree: code imports between components with no `uses` or `flows_to` in the architecture; architecture links with no import evidence; an `owns` prefix that matches no file; a `covers:` tag naming an unknown requirement; a WP merged in K3 whose Jira issue is not Done (from the map).

## Errors and fail modes

- Exit 0: built or answered. Exit 1: the graph fails K7 validation, or an unknown node id is asked for ("no node 'X'; closest: Y"). Exit 2: a missing `work.toml`, an unreadable file, `git` missing for a git-based layer, or a query run with no `.melam/graph.json` ("run melam graph build").
- A bad source file (a `.py` that does not parse) is skipped with one warning line, not fatal.

## Tests

- `tests/graph/test_plan_layer.py::test_nodes_and_edges_from_work_toml`
- `tests/graph/test_plan_layer.py::test_sys_and_plat_prefixes_and_component_mapping`
- `tests/graph/test_plan_layer.py::test_owns_makes_path_nodes_and_edges`
- `tests/graph/test_plan_layer.py::test_two_builds_differ_only_in_generated_at`
- `tests/graph/test_model.py::test_validate_rejects_dangling_and_duplicate_edges`
- `tests/graph/test_code_layer.py::test_python_imports_resolved_with_line`
- `tests/graph/test_code_layer.py::test_ts_regex_imports_get_confidence_0_9`
- `tests/graph/test_cochange.py::test_threshold_and_score`
- `tests/graph/test_query.py::test_impact_follows_directions_and_marks_lanes_to_pause`
- `tests/graph/test_query.py::test_ready_equals_k2_ready`
- `tests/graph/test_query.py::test_conflicts_reports_owns_and_cochange`
- `tests/graph/test_query.py::test_coverage_and_drift_findings`

## Reuse

- The reference project's `scripts\dev\spec_coverage.py`: the comment-tag regex and the requirement loader.
- The architecture loaders from the reference project's `docs/architecture/` tooling and the `sessionDates` idea in `Desktop\Claude\vault\.dashboard\scan-projects.mjs` (for the age of hotspots).

## Open questions

- K7 has no id rule for pages, environments or releases. This LLD uses `page:<title>`, `env:<id>` and `release:<tag>`; K7 should list them.
- K7 `source` has no form for git evidence; `{"key": "git:<n>"}` stretches the meaning of `key`.
- K7 lists `requirement` as a plan-layer type but the plan layer has no source for it.
- Where release records live is not defined (assumed `docs/releases/`).
- K6 gives `melam graph ...` no arguments or `--json`; this LLD assumes a positional node or wave and text output.
