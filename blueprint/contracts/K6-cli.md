# K6: the `melam` CLI

> Contract. Frozen: `blueprint/BASELINE.lock` lists it, so it changes only through an ACR. The
> version and its approval come from `python -m melam.guard status`.

The CLI is run as `uv run melam <command>` or `python -m melam <command>`. It uses the Python 3.11
standard library only. Output is human text by default, and `--json` where noted.

| Command | Does | Stage |
|---|---|---|
| `melam check` | Validates K1 and K5 invariants and lock consistency | 2 (a scratch version exists in Stage 1) |
| `melam plan [--json] [--lanes N] [--write]` | Waves, critical path, conflicts, ready set and ETA (K2). `--write` regenerates `ROADMAP.md` | 2 |
| `melam event <id> <event> [--by B] [--ref R] [--note N]` | Appends one K3 event | 2 |
| `melam status [--json]` | The folded state of every WP, gate and ACR | 2 |
| `melam brief [--wp ID]` | Resume brief; with `--wp`, writes that lane's brief (K4) | 2 |
| `melam lanes select\|report\|card\|order` | C05: pick the next ready WPs up to `lanes.max`; record a report line as a K3 event; write a PR's merge card; print the merge order | 2 |
| `melam inbox [--json]` | Everything waiting on Roshan, in merge order: ACR PRs, gates, PRs to merge, lane questions | 2 |
| `melam arch status` | Effective baseline version, its files, and where it was approved (merge PR, author, date) | 1 |
| `melam arch lock` | Writes `blueprint/BASELINE.lock` from the frozen files (K8) | 1 |
| `melam arch verify [--base REF]` | Checks the baseline rules (K8); this is the CI `arch-verify` step | 1 (CI in 2) |
| `melam acr new <slug>` | Scaffolds `blueprint/changes/ACR-NNN-<slug>.md` on a new `acr/` branch | 2 |
| `melam sync [--apply] [--create-space] [--create-project]` | Mirrors (C07). A dry run is the default and sends GETs only. Creating the Confluence space or the Jira project needs its flag plus `--apply`, and Roshan's go. Without the flag, a missing space or project is reported and that half is skipped | seed in 1, full in 2 |
| `melam graph build\|impact\|ready\|conflicts\|coverage\|why\|drift [NODE] [--json]` | Knowledge graph (K7) | build in 1, the rest in 3 |
| `melam retro [--json] [--write]` | Pilot metrics (K3). `--write` saves `docs/retro/<date>-retro.md` | 2 |
| `melam adopt [--repo PATH]` | Read-only discovery of an existing project: as-is blueprint draft and drift report (C12) | 3, only if picked at G2 |

In Stage 1 the guard is reachable as `python -m melam.guard <hook|pre-commit|verify|lock|status>`
and the mirror as `python -m melam.mirrors.push [--apply]`. Stage 2 wires both into `melam`.

## Exit codes

| Code | Meaning |
|---|---|
| 0 | OK, allowed, or no changes needed |
| 1 | A check failed, or an action was refused (guard) |
| 2 | Usage or environment error: a missing `.env` key, no network, a bad argument |

An expected failure prints **one plain line** saying what went wrong and what to do. It never
prints a traceback, a token or a hostname.
