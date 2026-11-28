# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this repo is

Melam (മേളം, "the ensemble") is an architecture-first, parallel build system for Claude Code. It
is a stdlib-only Python CLI, packaged as a plugin later. Melam builds itself with its own method,
so the rules below apply to every change here. Read these first:

- `docs/method.md`: the method (rules, Start vs Adopt, gates, ACRs, executors, tiers).
- `blueprint/architecture/system.md`, `platform.md`, `devops.md`: the architecture.
- `ROADMAP.md`: what is being built now. It is generated, so never edit it.
- `docs/retro/2026-11-23-kaval-retrospective.md`: why Melam exists.

## Commands

```bash
uv sync                                                   # dev env (pytest, ruff, mypy)
uv run pytest -q                                          # all tests (importlib import mode)
uv run pytest tests/guard/test_hook.py::test_name -q      # one test
uv run ruff check .                                       # lint (line length 100)
uv run mypy --strict melam                                # types; must stay clean

uv run melam check                                        # validate work.toml, melam.toml, the lock
uv run melam plan                                         # waves, critical path, ready set (K2)
uv run melam plan --write                                 # regenerate ROADMAP.md
uv run melam sync                                         # mirrors; dry run = GETs only (--apply writes)

uv run melam arch status|lock|verify                      # frozen baseline (K8)
bash scripts/dev/install-hooks.sh                         # pre-commit: gitleaks + baseline rules
gitleaks dir .                                            # scan the working tree
```

`melam <command>` is contract K6; `python -m melam.guard ...` is the same guard that `melam arch` calls.

## The big picture

- **`blueprint/` is the one authored source.**
  - `architecture/` and `contracts/` are **frozen**.
  - `components/` holds the LLD per component and is free.
  - `work.toml` holds the work packages and gates; their status is never stored there.
  - `changes/` holds the ACRs.
- **Frozen = whatever `blueprint/BASELINE.lock` on `origin/main` (else `main`) lists.**
  - The lock has the version (`ARCH-x.y`) and a sha256 per file, with CRLF→LF before hashing.
  - With no lock on main (Inception), nothing is frozen.
  - The approval record is the merge that changed the lock, not anything in the file.
- **Contracts K1–K8** are the interfaces between components. They are what makes work packages
  parallel: both sides build against a frozen contract. Match them exactly.
- **Components C01–C12** each live in their own `melam/<name>/` package and own that prefix
  (`architecture.toml`, `owns`). The CLI dispatcher (`melam/cli.py`, WP-10) only routes to each
  package's `main()`. Do not put logic in it.
- **`.melam/` is local, gitignored state:**
  - `events.jsonl` (append-only, K3): the source of all status;
  - `graph.json` (K7, generated);
  - `jira-map.json`, which keeps the mirror idempotent;
  - lane briefs and the control-tower source.
- **Generated, never hand-edited:** `ROADMAP.md`, `.melam/graph.json`, the Jira/Confluence
  content and the control tower. Change the source (`work.toml`, the docs) and regenerate.

## How work runs here

1. **One work package (WP) = one lane = one branch** (`wp/<WP-id>-<slug>`) **= one PR** with its
   proof inside: each acceptance criterion with its evidence. Change only files in that WP's
   `owns` (from `blueprint/work.toml`).
2. **Roshan merges every PR**, as each one arrives or in one sitting. Claude never merges, never
   pushes to `main` and never commits on `main`. The merge guard and the `pre-commit` hook
   enforce this.
3. **Frozen files change only through an ACR.**
   - Create the branch `acr/ACR-NNN-<slug>` and write `blueprint/changes/ACR-NNN-<slug>.md`
     (why, change, alternatives, impact, migration, rollback).
   - Make the change, then bump the lock with `python -m melam.guard lock --version ARCH-x.y`.
   - Open the PR. Roshan's merge approves it; closing it rejects it.
   - The guard hook explains this when it blocks an edit.
4. **Lean DoD:**
   1. every AC has its evidence in the PR;
   2. tests first, then pytest, ruff and mypy are green;
   3. only `owns` files changed;
   4. an ADR only if a decision with real alternatives was made.

   There are no separate "record" PRs, and no per-story journal, lab or ROADMAP edits.
5. **Scope froze at G1.** Put new ideas in the vault inbox, not in `work.toml`, until G2.
6. **Record state as events**, one line per state change (K3). At wave end, regenerate the mirrors.
7. **Lanes run as native Claude Code background sessions or subagents**, each in its own
   worktree. They report with one line: `WP-07: pr-open — #12 …`. Never run two lanes in one
   folder: Kaval had a real collision that way.

## Conventions that are easy to get wrong

- **Python 3.11, standard library only at runtime.** `pyproject.toml` has no runtime dependencies,
  and must keep none.
- **Windows first.**
  - Commands must work in Git Bash and PowerShell.
  - Compare paths case-insensitively, as repo-relative POSIX.
  - `.gitattributes` keeps `*.sh`, `*.py`, `*.toml` and `*.md` as LF.
- **No planning-site hostname, email, account ID or tenant ID in any committed file.**
  - Write `$JIRA_SITE_URL`. gitleaks rules (`.gitleaks.toml`, copied from the reference project) block it at
    commit time.
  - `.env` holds `JIRA_SITE_URL`, `JIRA_EMAIL` and `JIRA_API_TOKEN`. It is read lazily, only when a
    sync runs.
  - Never print these values, and never put them in `melam.toml` (K5: keys only).
- **Expected failures print one plain line and exit 1 (refused) or 2 (usage or environment).**
  Never a traceback (K6).
- **Atlassian HTTP rules come from Kaval:**
  - a 30 s timeout per wait;
  - GETs retried, writes never repeated;
  - redirects never followed;
  - a dry run sends GETs only.
- **Commits:** a conventional type, a subject of at most 100 characters, the WP or ACR id in the
  subject or body.

## Related places

- **Vault note:** `Desktop\Claude\vault\projects\melam.md`. A pointer of at most 40 lines, not a
  changelog. History goes in the vault's `daily/`, decisions in `decisions/README.md`.
- **Reused code:**
  - Kaval's Atlassian client: `Desktop\Claude\AWS AI\scripts\tracking\`.
  - The reference project's spec format, `spec_coverage.py`, `architecture.toml` schema and `diagrams.py`:
    the reference project's repository.
- **Plugin home (Stage 3):** `Desktop\Claude\skill market\plugins\melam\`.
