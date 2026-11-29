# K8: ACR, `BASELINE.lock` and the guard rules

> Contract. Frozen: `blueprint/BASELINE.lock` lists it, so it changes only through an ACR. The
> version and its approval come from `python -m melam.guard status`.

## `blueprint/BASELINE.lock`

```toml
version = "ARCH-1.0"          # ^ARCH-\d+\.\d+$
created = "2026-11-23"

[files]                       # every frozen file, relative POSIX path -> sha256
"blueprint/architecture/system.md" = "sha256:<64 hex>"
"blueprint/contracts/K1-blueprint-files.md" = "sha256:<64 hex>"
"melam/guard/rules.py" = "sha256:<64 hex>"
```

1. **Hashes** are sha256 of the file's bytes **after CRLF → LF**, so a Windows checkout hashes the
   same as Linux CI.
2. **`files` lists every frozen file:**
   - `blueprint/architecture/*`;
   - `blueprint/contracts/*`;
   - the guard's own modules (`melam/guard/*.py`);
   - the project's **enforcement files**, from `[guard].files` in `melam.toml` (K5; ACR-004). The
     default, when `[guard]` or `files` is absent, is `scripts/dev/install-hooks.sh`,
     `.claude/settings.json`, the plugin's `plugin/hooks/hooks.json` (which wires the guard in an
     installed plugin) and the CI workflow that runs `arch-verify`, `.github/workflows/ci.yml`
     (joined by ACR-002), so no PR can weaken the check that enforces the baseline. `lock` lists
     each one that exists. `files = []` means the project freezes none.

   The lock never lists itself, but it is always frozen. **A file is frozen when the lock lists
   it**, so an enforcement file is under the baseline exactly while it is in the lock.
3. **The effective lock** is the lock file as it is on `origin/main`. If that ref doesn't exist,
   it is the one on `main`. If neither has a lock, **nothing is frozen**, and only the merge rules
   below apply.
4. **Adding or removing a file in `files` is itself a baseline change:** it needs an ACR. The CI
   workflow that runs `arch-verify` joined this way, through ACR-002.
5. **The approval record is the merge, not the file.** `melam arch status` reads it from git or
   GitHub: the merge commit or PR that last changed the lock on `main`, who merged it, and when.

## ACR document: `blueprint/changes/ACR-<nnn>-<slug>.md`

```markdown
# ACR-003: <title>

| Field | Value |
|---|---|
| Kind | minor (additive) / major (breaks something) |
| Version | ARCH-1.2 → ARCH-1.3 |
| Affects | the frozen paths changed |
| Impact | the WPs and lanes affected (from `melam graph impact`) |
| Status | proposed. Approval = Roshan merges this PR; closing it rejects it |

## Why
## Change
## Alternatives considered
## Impact
## Migration
## Rollback
```

## Guard rules

### PreToolUse hook: `python -m melam.guard hook`

Claude Code passes the hook its JSON on stdin (`tool_name`, `tool_input`, `cwd`). To deny, the hook
prints:

```json
{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
 "permissionDecisionReason": "<what was blocked and how to file an ACR>"}}
```

and exits 0. To allow, it exits 0 and prints nothing.

1. **File tools** (`Edit`, `Write`, `MultiEdit`, `NotebookEdit`): take `file_path` or
   `notebook_path` and make it repo-relative POSIX, compared without case. If the path is frozen
   and the branch does not match `^acr/ACR-\d{3}-[a-z0-9-]+$`, **deny**. On an `acr/ACR-nnn-*`
   branch with no `blueprint/changes/ACR-nnn-*.md`, **deny** ("create the ACR doc first").
2. **Shell tools** (`Bash`, `PowerShell`): take `command`.
   - **Merge guard, always active**, deny:
     - `gh pr merge`, and `gh api` calls to a pull request's `/merge` endpoint;
     - `git merge` while the current branch is `main`;
     - a `git push` whose target is `main` (`main`, `HEAD:main`, `refs/heads/main`, or `--force`
       onto it), but only once `origin/main` exists. The first publish of a new repo is allowed.
   - **Frozen-path writes, deny outside `acr/*`** (best effort): an output redirect (`>`, `>>`),
     `tee`, `sed -i`, `rm`, `mv`, `cp`, `Set-Content`, `Out-File`, `Add-Content`, `Remove-Item`,
     `Move-Item` or `Copy-Item` naming a frozen path.
3. **Fail closed.** If the branch or lock cannot be read while the repo has an `origin/main` or
   `main`, deny edits under `blueprint/architecture/`, `blueprint/contracts/` and `melam/guard/`,
   and to `blueprint/BASELINE.lock`, `scripts/dev/install-hooks.sh`, `.claude/settings.json`,
   `plugin/hooks/hooks.json` and `.github/workflows/ci.yml`. Any other tool is allowed.
   The hook must answer within 2 s in total: git calls share one deadline, not a timeout each.

### pre-commit: `python -m melam.guard pre-commit`

Exit 1 with one plain line to refuse.

1. Refuse any commit on branch `main`, except a repository's first commit (no `HEAD` yet), which
   is the skeleton.
2. Staged changes to frozen paths are allowed only on `acr/ACR-nnn-*` with that ACR doc present
   (staged or committed).
3. If `blueprint/BASELINE.lock` is staged, every listed file's hash must match its staged content.
   If an effective lock exists, the version must be strictly higher.

### CI: `python -m melam.guard verify [--base REF]`

This is the required `arch-verify` check, with the default base `origin/main`. Exit 1 with one
plain line per problem.

1. **If no frozen path changed** against the base: the lock is unchanged and still matches the files.
2. **If a frozen path changed:**
   - the branch is `acr/ACR-nnn-*`;
   - the ACR doc exists;
   - the lock is updated, and every hash matches;
   - the version is bumped (a minor bump for `minor`, a major bump for `major`).
3. **With no effective lock** (Inception): the lock in the tree must match its files.
