# Melam: DevOps architecture

> **Frozen.** `blueprint/BASELINE.lock` lists this file, so it changes only through an ACR. The
> baseline version and its approval come from `python -m melam.guard status`. Machine-readable
> twin: `architecture.toml`, view `devops`.

## Branches

| Branch | Purpose | Who creates it | Who merges it |
|---|---|---|---|
| `main` | Always verified; the frozen baseline lives here | (initial skeleton only) | **Roshan only** |
| `wp/<WP-id>-<slug>` | One work package, one PR | A lane | Roshan |
| `acr/ACR-NNN-<slug>` | One architecture change, one PR | A lane, when the guard blocks it | Roshan (his merge is the approval) |
| `wp/inception` | Stage 1: all of Inception, as PR #1 | Coordinator | Roshan (puts ARCH-1.0 in force) |

There are no environment branches. Nothing is committed straight to `main` after the skeleton,
and the `pre-commit` hook refuses it.

## Commits

A conventional type (`feat`, `fix`, `docs`, `chore`, `test`, `ci`, `refactor`), a subject of 100
characters or fewer, and the WP or ACR id in the subject or the body. Commits use the GitHub
noreply address.

## From a lane to `main`

```mermaid
sequenceDiagram
  participant Lane
  participant GH as GitHub (CI)
  participant M as Melam
  participant R as Roshan
  Lane->>GH: push wp/WP-xx, open PR (proof inside)
  GH->>GH: lint · types · tests · gitleaks · arch-verify
  M->>GH: merge card (AC→evidence, owns, risk, impact, order)
  R->>GH: merge (stream or batch)
  M->>GH: rebase the other open lane PRs
  M->>M: end of wave: melam sync → ROADMAP, Jira, Confluence, control tower
```

## Checks

| Check | Where | Blocks |
|---|---|---|
| `PreToolUse` guard (C06) | Every local Claude Code session, subagent and worktree, via project `.claude/settings.json` | Edits to frozen paths outside `acr/*`; `gh pr merge`; `git merge` into `main`; pushes to `main` once `origin/main` exists |
| `pre-commit` (`scripts/dev/install-hooks.sh`) | Every local commit | Secrets and real hostnames (gitleaks); 12-digit account IDs; commits on `main`; frozen-path changes outside `acr/*`; a lock that does not match its files |
| CI (GitHub Actions, Stage 2) | Every PR | Failing lint, types or tests; gitleaks over the full history; **`arch-verify`**. Every executor respects this, cloud threads included |
| Ruleset on `main` (Stage 2) | GitHub | Direct pushes; merging without the required checks. It cannot tell Claude from Roshan, because local Claude sessions use Roshan's `gh` login, so the merge guard hook is the wall for local sessions |

Actions are pinned by commit SHA. Workflows get `contents: read` unless a job needs more.

## Versions and releases

| Thing | Scheme | Where |
|---|---|---|
| Architecture baseline | `ARCH-<major>.<minor>`; minor is additive, major breaks something | `blueprint/BASELINE.lock`; tag `arch-vX.Y` |
| Melam package and plugin | semver `0.y.z` until the pilot passes | `pyproject.toml`, `melam/__init__.py` |
| Plugin publication (Stage 3) | One entry in `skill market\.claude-plugin\marketplace.json` | `skill market\plugins\melam\` |

## Environments

| Environment | What runs | Gets |
|---|---|---|
| local | The `melam` CLI from the checkout (`uv run melam …`) | Any branch |
| installed plugin (Stage 3) | Melam as a Claude Code plugin from `skill market` | Tagged releases only |

There are no servers, so there is no staging or production for Melam itself. Projects that
**use** Melam keep their own environments and their G-live and G-prod gates.

## Mirrors schedule

At the end of each wave, and after every merged ACR, `melam sync --apply` rebuilds ROADMAP, Jira,
Confluence and the control tower. Running it twice in a row must report 0 changes.
