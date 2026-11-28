# C05: lanes — low-level design

LLD for ARCH-1.0. Free tier: changes through normal work packages. Built in Stage 2 (WP-14).

## Purpose

Run the coordinator's side of a lane. Pick which ready WPs to start, write each lane's brief (K4),
parse the lane's one-line report into a K3 event, build one merge card per PR and suggest the merge
order. C05 never starts an agent and never merges: it returns data and text, and the coordinator
(Claude Code) acts. Roshan merges every PR, never automatically.

## Owns

- Paths: `melam/lanes/`, tests in `tests/lanes/`.
- Provides K4. Uses K1 (C01 objects, `owns` helpers), K2 (plan dict), K3 (C04 `make_event`, fold), K7 (impact, when built).

## Interface

Modules: `select.py`, `brief.py`, `report.py`, `card.py`, `order.py`, `adapters.py`, `gh.py`, `__main__.py`.

- `select_lanes(plan: Mapping, work: Work, states: Mapping[str, str], lanes_max: int) -> list[str]`: WP ids to start now.
- `branch_name(wp: WorkPackage) -> str`: `wp/<WP-id>-<slug>`.
- `build_brief(wp: WorkPackage, work: Work, arch: Architecture, root: Path, coordinator: str) -> str`.
- `write_brief(root: Path, wp_id: str, text: str) -> Path`: `.melam/briefs/<WP-id>.md`.
- `parse_report(message: str) -> Report`: `Report(wp_id, status, summary, extras: dict[str, str])`.
- `report_to_event(r: Report, current_state: str) -> Event | None`: a C04 `Event`, or `None` when nothing changes.
- `build_card(wp: WorkPackage, pr: PrInfo, work: Work, plan: Mapping, ctx: CardContext) -> str`: Markdown.
- `merge_order(open_wps: list[WorkPackage], done: set[str]) -> list[OrderedPr]`: id, position, reason.
- `launch_plan(executor: str, wp: WorkPackage, brief: Path, root: Path) -> LaunchPlan`: data the coordinator runs.
- `rebase_plan(branches: list[str], root: Path) -> list[list[str]]`: argv lists, `git fetch` then `git rebase origin/main`, one pair per branch.
- `gh.py`: `pr_info(n: int) -> PrInfo`, `open_prs() -> list[PrInfo]`, `post_comment(n: int, body: str)`. Runs `gh` with an argv list (no shell), 30 s limit. No merge call exists.

CLI: K6 has no command for these, so Stage 2 exposes `python -m melam.lanes <select|brief|report|card|order>` and `melam brief --wp ID` (K6) calls `build_brief`. `melam event` (C04) is how a parsed report is appended.

## Behaviour

1. **Select.** Candidates = `plan["ready"]` that are WPs with state `todo` (K2's ready set also lists running items; C05 filters). Running count = WPs in state `running`. Free slots = `lanes_max - running`. Order candidates: critical-path members first, then id. Take one at a time and skip any whose `owns` overlaps a running WP or an already chosen one (C01 `owns_overlap`).
2. **Brief** follows K4 exactly: a table (Branch, Owns, Needs, Contracts, Size/risk, Report to), then Goal, ACs as `- [ ] AC<n> <text>`, Tests to write first, Contracts, DoD (lean text, fixed), Do not. Goal = the WP title plus the component's `definition` from `architecture.toml` when `component` is set. Contracts = `wp.contracts` plus contract ids in `needs`, each file inserted verbatim. Test names come from the `Tests` section of the component LLD (`blueprint/components/C<nn>-*.md`, lines that start with a backticked `tests/...::...`); with no component, the brief says to name one test per AC. Branch slug = title lowercased, non-alphanumerics to `-`, at most 30 characters cut at a word. "Report to" = env `MELAM_COORDINATOR`, else `coordinator`. No code in a brief. At most 150 lines excluding contracts, else `BriefError`.
3. **Report.** Only the first line is parsed: `^(WP-\d{2,3}): (started|pr-open|blocked|needs-input|done|failed) — (.{1,100})$`, with `-` or `--` accepted for the dash. Lines after it of the form `pr: #12`, `tests: 14 passed`, `acr: ACR-003`, `question: ...` fill `extras`. Mapping to K3: `started` to `started`; `pr-open` to `pr_opened` (ref = the `pr:` value, note = the `tests:` value or the summary); `blocked` and `needs-input` to `blocked` (note = `question:` or the summary, `needs-input:` prefixed); `failed` to `blocked` with note `failed: <summary>`; `done` to `done` only if the folded state is `merged`, else `None` (a lane cannot unlock its dependants by saying done before Roshan merges). `by` = `lane:<wp-id lowercased>`.
4. **Merge card** sections, in K4 order. Header: id, title, size, risk; a red banner `ACR: architecture change` when the branch is `acr/*`. AC to evidence: parse `AC<n>: <evidence>` lines in the PR body's `## Evidence` section; an AC with none shows `MISSING`. CI: one row per required check (`lint`, `types`, `tests`, `gitleaks`, `arch-verify`), `pass`, `fail` or `not reported`. Files vs owns: each changed file with a tick when inside `owns` (case-insensitive, C01 `path_in_owns`), a cross when outside; any cross also prints `OUTSIDE OWNS` on the header. Impact: from K7 `impact` when `.melam/graph.json` exists, otherwise the WPs that need this one and its component, labelled `from work.toml`. Conflicts: other open PRs whose changed files fall under this WP's `owns` or equal one of its files. Merge order: position and reason from step 5. The card is posted as a PR comment and included in the decision inbox (C06).
5. **Merge order** over open PRs (WPs in state `review`): repeatedly take the available set (every need inside the open set already placed) and pick the lowest `(risk: low before high, size: S before M before L, id)`. Reason text names which rule decided it. ACR PRs are listed first, separately; they land between waves.
6. **Launch plans.** `native`: `["claude", "--bg", "-n", "<WP-id>", "<prompt pointing at the brief>"]` run in a worktree on `branch_name`, or an `Agent` tool call spec with `isolation: "worktree"`. `projects`: the brief text to paste into a Projects thread (steered manually). `scion`: raises `NotAvailable` (spike later). Worktrees default to `.claude/worktrees/<WP-id>`, gitignored.
7. **After a merge** the coordinator calls `rebase_plan` for the other open lane branches. C05 builds the commands only.

## Errors and fail modes

- A malformed report: exit 1, one line `first line must be: <WP-id>: <status> — <summary>`; nothing is appended. Unknown WP id, bad `--lanes` or `gh` not logged in: exit 2.
- A brief that is too long, or names a missing contract file: exit 1 with the reason. A PR with no evidence section still produces a card (every AC `MISSING`).
- C05 contains no call to `gh pr merge`, `git merge` or `git push`; a test greps for them. The guard (C06) is the second wall.

## Tests

- `tests/lanes/test_select.py::test_respects_lanes_max_and_running_count`
- `tests/lanes/test_select.py::test_skips_owns_overlap_and_non_todo`
- `tests/lanes/test_brief.py::test_brief_has_k4_sections_and_table`
- `tests/lanes/test_brief.py::test_contracts_quoted_verbatim_and_150_line_cap`
- `tests/lanes/test_brief.py::test_test_names_taken_from_component_lld`
- `tests/lanes/test_report.py::test_parses_first_line_and_extras`
- `tests/lanes/test_report.py::test_bad_status_or_101_char_summary_rejected`
- `tests/lanes/test_report.py::test_maps_to_k3_events_and_done_needs_merged`
- `tests/lanes/test_card.py::test_files_outside_owns_flagged`
- `tests/lanes/test_card.py::test_missing_ac_evidence_and_acr_red_banner`
- `tests/lanes/test_order.py::test_dependency_then_lower_risk_then_smaller`
- `tests/lanes/test_adapters.py::test_native_launch_plan_and_scion_not_available`
- `tests/lanes/test_no_merge.py::test_source_has_no_merge_or_push_commands`

## Reuse

- C01 `owns_overlap` and `path_in_owns`, C02 plan dict, C04 `make_event`, C11 `impact` when built. No existing code to port.
- The report line format and the three lane statuses come from `docs/method.md` ("Lanes and executors").

## Open questions

- K4's example branch `wp/WP-07-first-push` is not what the slug rule gives for the title "First Jira/Confluence push". The slug rule above is this LLD's choice.
- Confirm the `claude --bg -n <name> "<prompt>"` argument order against the installed Claude Code before WP-14.
- Where do ACR PRs sit in the merge order? K4 gives no rule; this LLD lists them first.
