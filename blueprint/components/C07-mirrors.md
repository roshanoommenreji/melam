# C07: mirrors — low-level design

> LLD for ARCH-1.0. Free tier: changes through normal work packages. Built in Stage 1 (seed, WP-05: Jira and Confluence push) and Stage 2 (WP-12: `melam sync`, with ROADMAP). The control-tower generator is Stage 3, only if picked at G2.

## Purpose

C07 copies the repo into Jira, Confluence, ROADMAP and (later) the control tower. The repo is the source; the mirrors are generated and never hand-edited. A sync is idempotent: a second run with no repo change makes zero writes. A dry run is the default and sends GET requests only.

## Owns and contracts

- Owns `melam/mirrors/` (architecture.toml). Its tests live in `tests/mirrors/`, granted by the WP's `owns`.
- Uses K1 (`work.toml`: WPs, gates, stages), K3 (folded state, to move done work to Done), K5 (project and space keys, `[mirrors]`). Provides no contract.
- Reads `.env` keys `JIRA_SITE_URL`, `JIRA_EMAIL`, `JIRA_API_TOKEN`, only when a sync runs (K5 rule 4).

## Interface

Modules under `melam/mirrors/`:

- `http.py`: `load_env(root: Path) -> dict[str, str]` (lazy; missing key raises `MirrorEnvError`)
- `http.py`: `make_client(root: Path, *, apply: bool) -> Client`
- `http.py`: `Client.request(method: str, path: str, body: dict | None = None) -> tuple[int, dict]`. With `apply=False` any method but GET raises `WriteInDryRun`.
- `adf.py`: `task_list(items: Iterable[str]) -> dict`, `paragraph(text: str) -> dict`, `md_to_adf(md: str) -> dict`
- `desired.py`: `build_desired(root: Path) -> Desired` (epics, issues, links, pages, from K1 + K3 + the repo's Markdown)
- `jiramap.py`: `load(root: Path) -> JiraMap`, `save(root: Path, jmap: JiraMap) -> None` (atomic: write temp, replace)
- `jira.py`: `sync_jira(client: Client, desired: Desired, jmap: JiraMap, *, apply: bool, create_project: bool = False) -> list[Op]`
- `confluence.py`: `sync_confluence(client: Client, desired: Desired, jmap: JiraMap, *, apply: bool, create_space: bool = False) -> list[Op]`
- `push.py`: `main(argv: list[str] | None = None) -> int` (Stage 1: `python -m melam.mirrors.push [--apply]`)
- `sync.py`: `run(args: argparse.Namespace) -> int` (Stage 2: `melam sync [--apply]`, which runs ROADMAP, Jira, Confluence, then the tower)
- `tower.py` (Stage 3): `build_source(root: Path) -> str` writes `.melam/control-tower.html`

`Op` is `(kind: "create"|"update"|"link"|"transition"|"none", target: str, detail: str)`. K6 lists only `--apply` for `melam sync`; the flags `--create-space` and `--create-project` are extra and are accepted by `push.py` and `sync.py` (see Open questions).

## Behaviour

**Kaval HTTP rules (ported, never loosened).**
1. A 30 s limit per wait.
2. A GET is retried up to 3 times, waiting 1 s then 3 s. A POST, PUT or DELETE is never repeated.
3. A redirect is never followed, so the login never reaches another host.
4. Any failure prints one plain line naming the method and path (`GET /rest/api/3/issue/MELAM-4: no answer`). It never shows the host, the login or the token.

**Run order of `melam sync`.**
1. Render ROADMAP with the C02 renderer and compare it with `ROADMAP.md`. `--apply` writes it only if it differs.
2. Build `Desired` from `work.toml`, the K3 fold and the Markdown files.
3. Jira, then Confluence. Dry run prints one line per `Op`, then `N changes pending`, and exits 0. `--apply` runs them.
4. Stage 3 only: rebuild `.melam/control-tower.html`. Python cannot call the Artifact tool, so the coordinator publishes it and keeps the link in `.melam/control-tower.url`.

**Jira.**
1. One Epic per stage: "Stage 1 — Inception", "Stage 2 — Core". The Stage 3 epic exists only if `work.toml` has a stage-3 WP, which happens only after items are picked at G2.
2. One Story per WP: summary `WP-07: <title>`, parent the stage epic, labels `melam-WP-07`, `wave-<n>`, `size-<s|m|l>`, `risk-<low|high>`. The description names the stage, component and owns. The AC goes in as an ADF `taskList`. Wave comes from K2.
3. Each gate is a Task labelled `gate` and `melam-G1`. It sits in the epic of the highest stage among the WPs it needs (K1 gates have no stage).
4. Each `needs` entry between two issues becomes a "Blocks" link: the needed item blocks the item that needs it (outward = needed, inward = dependent). Contract ids in `needs` make no link. Before writing links, read each story's links so none is duplicated. After creating the first link, GET the dependent issue and check its `issuelinks` shows "is blocked by" the needed issue. If not, stop with exit 1 before any more links.
5. A WP or gate whose K3 state is `merged`, `done` or `passed` is moved to Done. Read `GET /rest/api/3/issue/<key>/transitions` and take the transition whose `to.statusCategory.key` is `done`. Skip it if the issue is already in that category.
6. Idempotency. `.melam/jira-map.json` holds `{"version": 1, "issues": {"WP-07": {"key": "MELAM-12", "hash": "…"}}, "pages": {"<title>": {"id": "…", "hash": "…"}}}`. Jira search is eventually consistent, so the map is the truth. The label search is used only when an id is missing from the map, and the map is saved after every create. An update is sent only if the hash of the desired fields differs.
7. A WP removed from `work.toml` is reported as an orphan and never deleted.

**Confluence.** Resolve the space with `GET /wiki/api/v2/spaces?keys=<key>`; it returns `id` and `homepageId`.
- The homepage (by `homepageId`) is updated with a short index.
- Its children: Method (`docs/method.md`), Kaval retrospective (`docs/retro/*-kaval-retrospective.md`), "Architecture baseline ARCH-x.y", and "Low-level design".
- The baseline page has children System, Platform, DevOps (`blueprint/architecture/*.md`) and one page per contract K1 to K8.
- "Low-level design" has children C01 to C12 (`blueprint/components/`).
- Each page: look the title up in the space, check its `parentId` is the expected parent (a clash under another parent is an error), then create, or PUT with the version plus one. Skip it if the content hash matches the map. Markdown becomes ADF with the ported `md_to_adf`; fenced blocks stay code blocks.
- When the baseline version changes (after an ACR), find the baseline page through its child "System architecture" and retitle it.

**Creating things.** A missing project or space is reported in a dry run. `--apply` alone does not create them; it needs `--create-project` or `--create-space`, and Roshan's go first.

## Errors and fail modes

- Exit 0: no changes, or dry run (it lists pending changes).
- Exit 1: Atlassian refused a write (4xx or 5xx, with the first error message, 200 characters at most), the link direction check failed, or a title clash. A missing project or space without its flag is not an error: it is reported, that half is skipped, and the exit is 0 (K6). A rerun is safe because the map is saved after each write.
- Exit 2: a missing `.env` key, no answer, a redirect, or HTTP 401 or 403 ("credentials rejected; check .env").
- No traceback is ever printed for these.

## Tests

- `tests/mirrors/test_push.py::test_dry_run_sends_only_get`
- `tests/mirrors/test_http.py::test_get_retried_three_times_with_1s_3s_waits`
- `tests/mirrors/test_http.py::test_write_is_never_repeated`
- `tests/mirrors/test_http.py::test_redirect_is_not_followed_and_error_hides_host`
- `tests/mirrors/test_jira.py::test_epic_per_stage_and_story_labels`
- `tests/mirrors/test_jira.py::test_needs_becomes_blocks_link_and_direction_is_verified`
- `tests/mirrors/test_jira.py::test_merged_wp_takes_transition_with_done_category`
- `tests/mirrors/test_jira.py::test_second_sync_makes_zero_writes`
- `tests/mirrors/test_confluence.py::test_page_tree_and_homepage_update`
- `tests/mirrors/test_confluence.py::test_title_under_wrong_parent_is_an_error`
- `tests/mirrors/test_env.py::test_import_reads_no_env_and_missing_key_exits_2`

## Reuse

Port from `Desktop\Claude\AWS AI\scripts\tracking\`:
- `atlassian_http.py` (the `send` loop, `_NeverFollow`, the error text). Rename the `KAVAL_ATLASSIAN_*` variables to `MELAM_ATLASSIAN_*`. Change the exit code from 1 to 2 for no answer or a redirect, as K6 requires.
- `atlassian.py`: `load_env` and `call`. Kaval reads `.env` when the module is imported; Melam must read it lazily.
- `jira_adf.py` (`checklist` becomes `task_list`) and the create flow and `transition` in `jira-sync.py`.
- `publish-confluence.py`: `md_to_adf`, `find_page`, `upsert_page`, `ensure_space` (REST v2).

New code: epics per stage, labels, links, the map, the page tree, `--create-project`.

## Open questions

- Method and devops text say "epic per wave"; this LLD follows the brief, one epic per stage. Waves are computed and can move, so stages are steadier.
- K6 does not list `--create-space` or `--create-project`. Add them by ACR, or keep them on `python -m melam.mirrors.push` only?
- The Stage 3 epic title and the project template for `--create-project` are not fixed. Default title: "Stage 3 — Extensions".
- Are the eight contracts direct children of the baseline page (as written above) or children of a "Contracts" page?
