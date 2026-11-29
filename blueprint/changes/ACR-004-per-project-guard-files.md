# ACR-004: The guard's enforcement-file list becomes a per-project setting

| Field | Value |
|---|---|
| Kind | minor (additive) |
| Version | ARCH-1.3 → ARCH-1.4 |
| Affects | `melam/guard/rules.py`, `melam/guard/lock.py`, `blueprint/contracts/K5-melam-toml.md` (new optional `[guard]` table), `blueprint/contracts/K8-acr-lock-guard.md` (rule 2), `blueprint/BASELINE.lock` |
| Impact | WP-11 and the other lanes: none. No lane reads these paths. Melam's own lock is unchanged in content (the default list is today's list). A second project's `melam check` goes green once it sets `[guard] files = []` |
| Status | proposed. Approval = Roshan merges this PR; closing it rejects it |

## Why

The guard hard-codes the files it freezes besides the baseline folders: `FROZEN_FILES` in
`melam/guard/rules.py` (`scripts/dev/install-hooks.sh`, `.claude/settings.json`,
`plugin/hooks/hooks.json`, `.github/workflows/ci.yml`). `lock.frozen_files()` and
`rules.matches_pattern()` both use that tuple.

A second project, an Adopt pilot in its own repository, has files with those names. Its
`melam check` fails with "X is frozen but not listed in BASELINE.lock". That project has not wired
`arch-verify` into its CI, and its `ci.yml` is edited by Dependabot, so it does not want to freeze
that file. What is an enforcement file is a fact about the project, not about Melam, so the list
has to be a project setting.

## Change

1. **K5** gains an optional table `[guard]` with one key, `files`: an array of repo-relative POSIX
   paths (the enforcement files: the CI workflow that runs `arch-verify`, the hook wiring, the
   hooks installer). Absent `[guard]` or absent `files` means the built-in default, which is
   today's four files, so Melam's own `melam.toml` and lock need no change. `files = []` means the
   project freezes no enforcement files. Each entry is a non-empty string, relative, with `/`
   separators only, no `..`, none of `*?[`, no `://` and no `@`. Unknown keys under `[guard]` are
   errors, like in every table.
2. **`melam/blueprint/settings.py`** accepts and validates `[guard].files` and exposes it as
   `Settings.guard_files` (`None` = default). Free tier, same PR.
3. **`melam/guard/lock.py`**: `frozen_files(root)` reads only `guard.files` from `melam.toml` at
   `root` (stdlib `tomllib`), validates it the same way and uses it instead of the built-in tuple.
   A bad value raises `LockError` with one plain line. A missing `melam.toml` or key means the
   default. The guard does not import `melam.blueprint`; the small validation is duplicated so the
   components stay decoupled.
4. **`melam/guard/rules.py`**: `FROZEN_FILES` is renamed `DEFAULT_ENFORCEMENT_FILES` (the old name
   stays as an alias). `matches_pattern()` no longer treats those files as frozen by name: the
   frozen set is the lock path, `FROZEN_DIRS`, `melam/guard/*.py` and whatever the lock lists. The
   list is no longer in the `parents` of `touches_frozen`, because `listed` already covers it.
   `FAIL_CLOSED_FILES` is unchanged: it applies only when the lock cannot be read.
5. **K8 rule 2** says the enforcement files come from `[guard].files` in `melam.toml`, default the
   four named files, and that a file is frozen when the lock lists it. Rule 3 is unchanged.
6. Re-lock as ARCH-1.4. C06's LLD (free tier) names the frozen set and is updated in the same PR.

Security argument. Before, a name match froze `ci.yml` even if the lock forgot it. Now it is
frozen exactly when the lock lists it. A PR cannot use that to unfreeze a listed file without an
ACR: dropping an entry from the lock changes `BASELINE.lock`, and dropping it from `[guard].files`
makes the next `lock` run write a lock without it, which also changes `BASELINE.lock`. The lock is
always frozen, so either change is a frozen-path change that `arch-verify` and the hook allow only
on an `acr/ACR-nnn-*` branch with its doc. Editing a listed file is denied the same way. If the
lock cannot be read, `FAIL_CLOSED_FILES` still denies edits to the four default files.

Tests: `tests/guard/test_rules.py` (default list unchanged; a name alone no longer freezes;
listed files are frozen), `tests/guard/test_lock_config.py` (the default, `files = []`, a custom
list, every bad entry, `lock` lists exactly the configured files, `verify` passes with `files = []`
and no `ci.yml` in the lock), `tests/guard/test_hook.py` (a listed `ci.yml` is denied off an ACR
branch and an unlisted one is allowed), `tests/blueprint/test_settings.py` (`[guard].files`).

## Alternatives considered

- **A hard-coded list per mode (start/adopt).** Mode says how a project began, not which files
  enforce its gates. An Adopt project that wires `arch-verify` would still be wrong. Rejected.
- **Detect `arch-verify` in `ci.yml` and freeze it only then.** Content sniffing in the guard is
  fragile, and a PR that removes the job would silently unfreeze the file. Rejected.
- **Freeze the files in the pilot anyway.** Dependabot edits `ci.yml`, so every dependency bump
  would need an ACR for a workflow that does not even run the guard. Rejected.

## Impact

- The guard gains no new frozen path and loses the by-name match. For Melam the frozen set is the
  same, because its lock lists all four files that exist.
- Guard tests that asserted `ci.yml`, `.claude/settings.json` or `install-hooks.sh` are frozen
  with an empty lock now put the file in the lock, which is how the rule reads from this ACR on.
- The pilot's `melam check` goes green after it adds `[guard] files = []` to its `melam.toml`.

## Migration

None for Melam: the default list is the old list. The pilot adds
`[guard]` and `files = []` to its `melam.toml`.

## Rollback

Revert the merge through a new ACR (ARCH-1.5) that restores the by-name match and the built-in
list. The lock version only goes up. A `[guard]` table in a project's `melam.toml` is then an
unknown table, so those projects would remove it in the same step.
