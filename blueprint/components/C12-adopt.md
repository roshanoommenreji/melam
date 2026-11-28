# C12: adopt — low-level design

> LLD for ARCH-1.0. Free tier: changes through normal work packages. Built in Stage 3, only if picked at G2. Stage 2's pilot does Adopt by hand on the pilot project's Phase 1.

## Purpose

Adopt is the way in for a project that is already live or half built. C12 reads the project without changing it, drafts its as-is architecture, and reports where the docs and the code disagree. Roshan corrects the draft at G-truth (about 15 minutes); the corrected draft becomes ARCH-1.0. It is automated only if the by-hand pilot shows it is worth it.

## Owns and contracts

- Owns `melam/adopt/` (architecture.toml). Tests in `tests/adopt/`, granted by the WP's `owns`.
- Uses K1 (it writes `architecture.toml` in the K1 schema) and K7 (it calls C11's code, decisions, delivery and runtime builders and compares the graph with the docs). Provides no contract.
- Reads: the code tree and imports, git hotspots and co-change, ADRs, specs, any existing `architecture.toml`, Jira issues, open PRs, tests, release records.
- Writes only under `blueprint/as-is/` and `.melam/`.

## Interface

Modules under `melam/adopt/`:

- `discover.py`: `discover(root: Path) -> Findings` (read-only; calls C11 builders)
- `inputs.py`: `read_code_tree(root: Path) -> list[Component]`, `read_hotspots(root: Path, days: int = 180) -> list[Hotspot]`, `read_existing_arch(root: Path) -> dict | None`, `read_open_prs(root: Path) -> list[OpenPR]`, `read_jira(root: Path, client: Client) -> list[Issue]`, `read_releases(root: Path) -> list[Release]`
- `draft.py`: `write_as_is(root: Path, f: Findings) -> list[Path]` (writes `blueprint/as-is/architecture.toml`, `system.md`, `platform.md`, `devops.md` and `contracts/`)
- `drift.py`: `drift_report(f: Findings) -> str` (Markdown for `blueprint/as-is/drift-report.md`)
- `card.py`: `g_truth_card(f: Findings) -> str` (Markdown for `blueprint/as-is/g-truth.md`)
- `plan_delta.py`: `import_inflight(root: Path, f: Findings) -> list[str]` (suggests WP stubs, seeds `.melam/jira-map.json`, appends `pr_opened` events)
- `__main__.py`: `main(argv: list[str] | None = None) -> int` for `python -m melam.adopt discover|report|card`. `melam adopt` is not in K6, so there is no `melam` subcommand until an ACR adds it.

## Behaviour

**By hand (Stage 2 pilot: the pilot project's Phase 1).** The checklist a person or a Claude session follows:
1. Intake: the change wanted next, what is live, what is in flight (open PRs, branches, tickets), freeze windows. Write `melam.toml` with `mode = "adopt"`.
2. Read the existing `architecture.toml` (reference project: `docs\architecture\architecture.toml`; Kaval: `Desktop\Claude\AWS AI\docs\architecture\architecture.toml`). Convert it to the K1 schema: `architecture.*` becomes `system.*`, and `azure.*` / `infra.*` become `platform.*`.
3. Map the code: top-level folders and their imports; list git hotspots (`git log --since=180.days --name-only`, most-changed files) and files that change together.
4. List the ADRs and specs, the open PRs (`gh pr list`), the Jira issues in flight, the tests and the release records.
5. Draft `blueprint/as-is/` (the trio, `architecture.toml`, a contract file for each live interface) and `drift-report.md`: where docs say one thing and code another.
6. List the live contracts (APIs, schemas, events) and mark each as frozen from day one.
7. For each live contract, name the characterisation test that pins today's behaviour. These are the first work packages.
8. Import in-flight work: each open PR or ticket becomes (or joins) a WP, never a duplicate.
9. Write the G-truth card (below) and give it to Roshan. He corrects the draft in a PR.
10. After G-truth, the corrected as-is becomes `blueprint/architecture/` as ARCH-1.0, the lock is written, and only the delta is planned.
11. Record every step that cost time. That log decides whether to automate.

**Automated (Stage 3).** `python -m melam.adopt discover`:
1. Refuse to run unless the working tree's `melam.toml` says `mode = "adopt"` (exit 1, one line).
2. **Components.** Cluster the code tree: a top-level or second-level folder with source files is a candidate. Merge two candidates when their files co-change at a score of 0.5 or more (C11 `co_changes`). Each candidate gets an `owns` prefix and a confidence. A prefix that overlaps another is split at the folder boundary. If an `architecture.toml` exists, its nodes seed the names and `sub` ids; new components get `C<nn>` after the highest existing one.
3. **Edges.** C11 import edges between components become `flows_to` candidates, marked derived with their count.
4. **Contracts.** Candidates are HTTP route definitions, OpenAPI or JSON Schema files, database migrations, event or message type definitions, and public package exports. Each becomes a draft `K<n>` file stating "live: frozen from day one".
5. **Truth sources.** Read ADRs and specs (C11 decisions layer), tests (`covers:` tags), release records (runtime layer), and, over GET only, Jira issues and `gh pr list --state open` for open PRs. Nothing is written to Jira or GitHub.
6. **Outputs**, all under `blueprint/as-is/`:
   - the draft architecture (`architecture.toml`, `system.md`, `platform.md`, `devops.md`, `contracts/`);
   - `drift-report.md`: docs against code (components documented but absent, imports undocumented, owner-less hotspots, specs with no tests);
   - `g-truth.md`, the card for Roshan.
7. **G-truth card** (one page): the components found, each with `owns` and a confidence, as yes/no questions ("Is `src/billing/` one component?"); the live contracts to freeze; the three biggest drift items; the in-flight work imported; the characterisation tests listed first. Roshan's corrections are edits in the PR. His merge passes the gate, and the coordinator records `gate_passed` for it.
8. **Import, not duplicate.** `plan_delta.import_inflight` matches an open PR or ticket to a WP by key in the branch or title. It pre-fills `.melam/jira-map.json` with the existing key so C07 never creates a second issue, and appends `pr_opened` with `ref` `#n` so the fold shows `review`.
9. **Rules that hold.** Live contracts are frozen from day one (they go in the first lock). Characterisation tests come before any change. The project keeps its own docs and DoD unless Roshan switches them. Only the delta is planned.

## Errors and fail modes

- Exit 0: draft, report and card written (or printed with no write needed).
- Exit 1: `mode` is not `adopt`, an output path is outside `blueprint/as-is/` or `.melam/`, or a draft failed K1 validation.
- Exit 2: not a git repository, `git` or `gh` missing when needed, no `.env` key for a Jira read, or no answer from Atlassian.
- If `gh` or Jira is unreachable, discovery continues without them and the card says which inputs were missing. A partial draft is never presented as complete.
- It never edits an existing source file or opens a PR.

## Tests

- `tests/adopt/test_discover.py::test_discover_writes_only_under_as_is_and_melam`
- `tests/adopt/test_discover.py::test_refuses_when_mode_is_start`
- `tests/adopt/test_inputs.py::test_reference_style_arch_converts_to_k1_schema`
- `tests/adopt/test_cluster.py::test_cochanging_folders_merge_into_one_component`
- `tests/adopt/test_cluster.py::test_overlapping_prefixes_are_split`
- `tests/adopt/test_contracts.py::test_live_contract_marked_frozen_from_day_one`
- `tests/adopt/test_drift.py::test_undocumented_import_and_missing_component_reported`
- `tests/adopt/test_card.py::test_card_fits_one_page_and_asks_yes_no_questions`
- `tests/adopt/test_import.py::test_open_pr_and_ticket_imported_not_duplicated`
- `tests/adopt/test_import.py::test_discovery_sends_only_get_requests`

## Reuse

- Existing architecture files for seeding and for tests: the Kaval and reference-project `architecture.toml` paths in step 2 above.
- The reference project's `scripts\dev\spec_coverage.py` (via C11) for specs and tests.
- C07's `Client` for read-only Jira; C11's co-change and import builders.

## Open questions

- Which clustering rule (folder depth, co-change threshold 0.5) matches the pilot project best? The by-hand pilot should record the numbers.
- Where should draft live contracts go: `blueprint/as-is/contracts/` as proposed, or straight into `blueprint/contracts/` after G-truth?
- `melam adopt` needs a K6 ACR before Stage 3 wires it.
