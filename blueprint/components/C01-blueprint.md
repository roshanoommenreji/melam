# C01: blueprint — low-level design

LLD for ARCH-1.0. Free tier: changes through normal work packages. Built in Stage 2 (WP-10; a scratch check exists in Stage 1).

## Purpose

Load `blueprint/work.toml` and `blueprint/architecture/architecture.toml` into typed, immutable
objects and check every K1 invariant. It is the only code that reads those two files; C02, C03,
C05 and C11 take its objects. It also loads `melam.toml` (K5), because `melam check` validates it
and no other component provides that loader.

## Owns

- Paths: `melam/blueprint/`, tests in `tests/blueprint/`.
- Provides K1. Uses K5 (settings loader) and the contract files `blueprint/contracts/K<n>-*.md` (existence only).

## Interface

Modules: `model.py` (frozen dataclasses), `work.py`, `arch.py`, `settings.py`, `paths.py`, `check.py`.

- `load_work(path: Path) -> Work`: parse and shape-validate `work.toml`; raises `BlueprintError`.
- `load_architecture(path: Path) -> Architecture`: same for `architecture.toml` (views system, platform, devops).
- `load_settings(path: Path) -> Settings`: `melam.toml` (K5); unknown tables or keys and any `merge.auto` raise.
- `line_index(path: Path) -> dict[str, int]`: id to line number of its `id = ` line (C11 needs it for K7 `source.line`; `tomllib` gives no lines).
- `norm_owns(entry: str) -> str`: lower-cased POSIX form; rejects `..`, leading `/`, drive letters, backslashes.
- `owns_overlap(a: str, b: str) -> str | None`: the shorter prefix if the two entries overlap, else `None`.
- `path_in_owns(path: str, owns: Iterable[str]) -> bool`: true when the repo-relative POSIX path is covered by an entry (C05 uses it for "files vs owns").
- `check_work(work: Work, *, contract_ids: set[str], frozen: Iterable[str]) -> list[Problem]`: K1 invariants 1-5 and 7-9.
- `check_architecture(arch: Architecture, *, contract_ids: set[str]) -> list[Problem]`: the architecture.toml invariants.
- `contract_ids(root: Path) -> set[str]`: `K<n>` for each file `blueprint/contracts/K<n>-*.md`.
- `Problem(code: str, subject: str, message: str)`: one plain line when printed.

Types: `Work(project, gates, wps)`, `WorkPackage(id, title, stage, needs, owns, size, risk, lane, component, contracts, ac)`,
`Gate(id, title, kind, needs)`, `Architecture(meta, views, flows, environments)`.

CLI served: `melam check` (K6, with C10). It calls `check_work`, adds invariant 6 from C02's `conflicts`
(C01 must not import C02), and adds lock consistency from C06.

## Behaviour

1. `load_*` reads bytes, decodes UTF-8, calls `tomllib.loads`. A `TOMLDecodeError` becomes a `BlueprintError` naming the file and line.
2. Shape check: required keys present, values match the patterns and enums in K1 (`WP-\d{2,3}`, `G\d+`, stage 1-3, size, risk, lane, kind, component, contracts). Unknown keys in `work.toml` are warnings, not errors (K1 is silent).
3. Ids: unique across WPs and gates (invariant 1). Each `needs` entry is a WP id, a gate id, or a contract id with a file (2).
4. Cycles (3): Kahn over WP and gate nodes (contract ids are not nodes); the leftover set is reported in sorted order.
5. `owns` (4): normalise, then compare case-insensitively. An entry ending in `/` is a directory prefix covering anything below it. Any other entry is one file and covers only itself. Two entries overlap when they are equal or one is a directory prefix of the other (so `melam/cli.py` and `melam/cli.pyx` do not overlap).
6. Frozen paths (5): a WP `owns` entry that overlaps `blueprint/BASELINE.lock`, `blueprint/architecture/`, `blueprint/contracts/`, `melam/guard/` or any path in `frozen` (the lock's files, passed in by the caller) is a problem. Exempt: a WP listed in `needs` of a gate of kind `plan`.
7. A gate with `owns`, `size`, `risk` or `ac` is a problem (7). A WP without `ac` is a problem (8). A `status` key anywhere is a problem (9).
8. `check_architecture`: node ids unique per view; edges and step `from`/`to` resolve within their view or flow; `kind` values in the allowed sets; every `system` node of kind `component` or `guard` has `sub = "C<nn>"` and non-empty `owns`; `provides` and `uses` ids exist in `contract_ids`; no string contains `://`, `@`, `.atlassian`, a 12-digit run, or a token-looking prefix (`ATATT`, `ghp_`). gitleaks stays the real scan.
9. Problems are sorted by `(code, subject)` so output is stable.

## Errors and fail modes

- Exit 0: no problems (warnings printed). Exit 1: one or more problems, one line each, no traceback.
- Invalid TOML or a bad shape is a failed check: exit 1, message names the file and line.
- Exit 2 (environment): file missing, unreadable or not UTF-8. Message names the file and what to do.
- Never prints values from `.env`. Never reads `.env` at import or load time.
- A path with a backslash or a drive letter in `owns` is a problem (the file is POSIX); absolute Windows paths are only accepted as arguments to the loaders, never inside `owns`.

## Tests

- `tests/blueprint/test_work.py::test_loads_valid_work_toml`
- `tests/blueprint/test_work.py::test_duplicate_id_across_wp_and_gate_rejected`
- `tests/blueprint/test_work.py::test_unknown_need_rejected_but_contract_id_with_file_accepted`
- `tests/blueprint/test_work.py::test_cycle_reported_with_members`
- `tests/blueprint/test_work.py::test_gate_with_size_rejected`
- `tests/blueprint/test_work.py::test_status_key_rejected`
- `tests/blueprint/test_owns.py::test_directory_prefix_overlaps_file_inside_it`
- `tests/blueprint/test_owns.py::test_overlap_ignores_case_and_backslash_rejected`
- `tests/blueprint/test_owns.py::test_frozen_path_rejected_unless_plan_gate_wp`
- `tests/blueprint/test_arch.py::test_real_architecture_toml_passes`
- `tests/blueprint/test_arch.py::test_component_without_owns_rejected`
- `tests/blueprint/test_settings.py::test_merge_auto_and_url_values_rejected`

## Reuse

- Stdlib `tomllib` only. Shape of the `architecture.toml` reader: the reference project's `scripts\tracking\dashboard.py` (`read_architecture`, lines 471-478); Melam drops its placeholder substitution.
- The Stage 1 scratch check (a script that enforces K1 until `melam check` exists): port its cases into the tests above, then delete it.
- `scripts/dev/install-hooks.sh` is C06's, not reused here.

## Open questions

- K1 invariant 5's exception ("a WP in a `plan` gate") is applied unconditionally here so `melam check` stays green after Inception merges. Confirm.
- Should unknown keys in `work.toml` be errors like K5's? K1 does not say.
