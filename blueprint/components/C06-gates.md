# C06: gates — low-level design

LLD for ARCH-1.0. Free tier: changes through normal work packages (the code it describes is frozen: see Open questions). Built in Stage 1 v0 (WP-09: guard hook, pre-commit, lock, verify) and Stage 2 (WP-11: CI `arch-verify` workflow, `main` ruleset, `melam acr` in `melam/acr/`). The decision inbox is C05's (WP-14).

## Purpose

Keep the approved baseline frozen and keep Claude from merging. C06 holds the `BASELINE.lock`
logic, the PreToolUse hook, the pre-commit rules and the CI `arch-verify` check (all K8), plus
gate nodes, the ACR helper and the decision inbox. It fails closed. The guard core imports only the
Python standard library and itself, so it can be frozen on its own.

## Owns

- Paths: `melam/guard/`, tests in `tests/guard/`; Stage 2 also `.github/workflows/ci.yml` and `.github/rulesets/main.json`.
- Provides K8. Reads K1 (gate kinds) and K3 states only as plain data passed in. Serves K6 `arch status|lock|verify` (Stage 1, as `python -m melam.guard`) and `acr new` (Stage 2).

## Interface

Stage 1 modules (as built): `rules.py` (pure: paths, frozen test, shell analysis, deny texts), `gitio.py` (git subprocess wrappers), `lock.py`, `hook.py`, `__main__.py`.

- `rules.is_frozen(rel: str, listed: Collection[str]) -> bool`; `rules.to_repo_relative(raw: str, root: str, cwd: str | None) -> str | None`.
- `rules.acr_id(branch: str) -> str | None`; `rules.bump_kind(old: str, new: str) -> str | None`; `rules.next_minor(v: str) -> str`.
- `rules.analyse_shell(command: str) -> ShellFacts`; `rules.push_hits_main(p: PushFact, branch: str) -> bool`.
- `rules.file_edit_reason(rel: str, version: str, branch: str, acr_doc_exists: bool) -> str | None`.
- `lock.effective_lock(root: str, ref: str | None = None) -> Effective | None`; `lock.write_lock(root: str, version: str, created: str | None = None) -> int`.
- `lock.hash_bytes(data: bytes) -> str`; `lock.tree_problems(root: str, lk: Lock) -> list[str]`; `lock.hash_problems(lk, read) -> list[str]`.
- `hook.decide(payload: object) -> str | None` (a deny reason or `None`); `hook.main() -> int`.
- `python -m melam.guard hook | pre-commit | verify [--base REF] [--branch B] | lock [--version V] | status`.

Stage 2 additions: `acr.new_acr(root: str, slug: str, kind: str = "minor") -> str` (returns the doc path); `gates.gate_status(gate: Mapping, states: Mapping[str, str]) -> str` (`waiting`, `ready`, `passed`); `inbox.build_inbox(items: Mapping[str, Sequence[Mapping]]) -> list[InboxItem]`; `inbox.render_inbox(items) -> str`. All take plain data, so the guard never imports C01 or C04.

## Behaviour

1. **Frozen set.** Exactly: every file in the effective lock, `blueprint/BASELINE.lock`, anything under `blueprint/architecture/` and `blueprint/contracts/`, `melam/guard/*.py`. The enforcement files (`[guard].files` in `melam.toml`, K5; default `scripts/dev/install-hooks.sh`, `.claude/settings.json`, `plugin/hooks/hooks.json`, `.github/workflows/ci.yml`) are frozen when the lock lists them, not by name (ACR-004). `lock.enforcement_files(root)` reads only that key with `tomllib`; the guard never imports C01. Compared case-insensitively on repo-relative POSIX paths. Windows input (backslashes, `C:\` or Git-Bash `/c/` roots, `..`) is canonicalised first.
2. **Effective lock** = `blueprint/BASELINE.lock` on `origin/main`; if that ref is missing, on `main`; if neither has one, nothing is frozen and only the merge rules apply.
3. **Hash** = sha256 of the bytes after CRLF to LF, written as `sha256:<hex>`. `melam arch lock` rebuilds the file set from rule 1's patterns, sorts it, writes LF only, and refuses on a non-ACR branch once a lock is in force. Default version: `ARCH-1.0` first time, else the next minor (`--version` overrides; it must be a strict bump).
4. **Hook.** Reads the JSON on stdin. File tools: relative path, frozen test, then the deny rules of K8 (not an `acr/ACR-nnn-*` branch, or an ACR branch with no `blueprint/changes/ACR-nnn-*.md`). Shell tools: `analyse_shell` splits quote-aware into commands (looks inside `bash -c`, strips heredoc bodies) and reports `gh pr merge` (and `gh api .../pulls/N/merge`), `git merge`, `git push` targets, and write targets (redirects, `tee`, `sed -i`, `rm`, `mv`, `cp` destination, PowerShell cmdlets). Denied always: `gh pr merge`; `git merge` on `main`; a push that hits `main` (explicit, `HEAD` while on main, no refspec while on main, `--all`, `--mirror`) once `origin/main` exists. Denied outside `acr/*`: a write target that is frozen. Output on deny: the K8 JSON on stdout, exit 0; allow prints nothing.
5. **Fail closed.** If git, the branch or the lock cannot be read while the repo has `origin/main` or `main`, deny writes under `blueprint/architecture/`, `blueprint/contracts/` and `melam/guard/` (found by reading `.git` directly), and pushes to main. Any other tool is allowed. A hook crash or unreadable stdin allows (exit 0) so unrelated tools never break.
6. **Pre-commit.** Refuse a commit on `main`. With an effective lock, refuse staged frozen paths unless the branch is `acr/ACR-nnn-*` and that ACR doc is staged or tracked. If the lock is staged, every listed file's staged bytes must hash as listed, and the version must be a strict bump of the effective one. One plain line per refusal on stderr, exit 1.
7. **`verify` (CI).** Base = `--base`, else `origin/main`, else `main`; branch = `--branch`, else `$GITHUB_HEAD_REF`, else HEAD. No effective lock (Inception): the tree's lock must match its files (same file set and hashes). Frozen paths unchanged: the tree's lock must still match. Frozen paths changed: the branch is an ACR branch, its doc exists, the lock changed and matches, the version is a bump (minor = same major, higher minor; major = higher major) whose kind equals the doc's `Kind` row. One line per problem, exit 1.
8. **`status`** prints the baseline version and file count, whether the tree matches, and the approval record: the last commit on the effective ref that touched the lock (sha, author, date, `#PR` from the subject).
9. **Stage 2.** `.github/workflows/ci.yml` (job `arch-verify`, `pull_request` to `main`, `contents: read`, checkout `fetch-depth: 0`, pinned action SHAs, Python 3.11, `python -m melam.guard verify --base origin/main`). `.github/rulesets/main.json` (no direct push or force push, require a PR, required checks `lint`, `types`, `tests`, `gitleaks`, `arch-verify`), applied with `gh api`. `melam acr new <slug>`: slug `[a-z0-9-]{1,40}`; next number = highest `ACR-nnn` among docs and local or remote `acr/` branches, plus one; create `acr/ACR-nnn-<slug>` from `origin/main`; write the K8 doc template with Version `ARCH-x.y -> ARCH-x.(y+1)`; leave the lock for `melam arch lock`. Inbox order: open ACRs (red), gates `ready` for Roshan, PRs in suggested merge order, `needs-input` questions. A gate is `ready` when all its `needs` are done and it is not `passed`; Roshan's "go" is recorded as `gate_passed` by the coordinator (`melam event`).

## Errors and fail modes

- Exit 0 allowed or ok; 1 refused or check failed (one plain line each, no traceback, no hostname or token); 2 usage or environment (not in a git repo, base ref missing: "fetch it first", bad version, git failed).
- A malformed lock is a read failure, so it fails closed. Missing `BASELINE.lock` in the tree while an effective lock exists fails `verify`.
- Limits (best effort, CI is the backstop): shell writes through interpreters (`python -c`), `git apply` or `git checkout -- <path>` are not recognised.

## Tests

- `tests/guard/test_rules.py::test_windows_paths_normalise_and_compare_case_insensitively`
- `tests/guard/test_rules.py::test_analyse_shell_finds_merge_push_and_write_targets`
- `tests/guard/test_lock.py::test_hash_ignores_crlf_and_lock_is_deterministic`
- `tests/guard/test_lock.py::test_effective_lock_origin_main_then_main_then_none`
- `tests/guard/test_hook.py::test_denies_frozen_edit_off_acr_and_allows_with_doc`
- `tests/guard/test_hook.py::test_denies_gh_pr_merge_git_merge_on_main_and_push_main`
- `tests/guard/test_hook.py::test_first_push_allowed_until_origin_main_exists`
- `tests/guard/test_hook.py::test_fail_closed_when_lock_unreadable`
- `tests/guard/test_hook.py::test_deny_json_shape_exit_zero_and_under_two_seconds`
- `tests/guard/test_cli.py::test_pre_commit_refuses_main_frozen_change_and_stale_lock`
- `tests/guard/test_cli.py::test_verify_no_change_acr_change_and_inception_cases`
- `tests/acr/test_acr.py::test_new_acr_numbers_branch_and_template` (Stage 2, WP-11)

## Reuse

- Stage 1 code already exists in `melam/guard/` and `tests/guard/`; this LLD describes it. WP-11 adds `melam/acr/` beside it; `melam/guard/` itself changes only through an ACR.
- `scripts/dev/install-hooks.sh` (frozen) installs the pre-commit hook, which calls `python -m melam.guard pre-commit` when `melam/guard/__main__.py` exists. The hook entry in `.claude/settings.json` runs `python -m melam.guard hook` on `Edit|Write|MultiEdit|NotebookEdit|Bash|PowerShell`.

## Open questions

- Resolved before the freeze: WP-11's code goes in the free package `melam/acr/`, never in `melam/guard/`. The CI workflow joins `BASELINE.lock` through ACR-002 (ARCH-1.2; ACR-001 fixed `guard status`).
- K8 requires the hook to answer within 2 s, but `gitio.TIMEOUT` is 5 s per git call with no overall deadline.
- Settled by ACR-004: the enforcement-file list is per project (`[guard].files`), so a second project with its own `ci.yml` does not freeze it by accident. `FAIL_CLOSED_FILES` stays the four default names: it only applies when the lock cannot be read.
- Settled by ACR-002: `ci.yml` is in the lock, so a lane cannot weaken `arch-verify`. The ruleset file is not, because GitHub, not git, enforces it.
- Claude pushes with Roshan's own `gh` login, so the ruleset cannot tell them apart. The hook and `arch-verify` are the real wall.
