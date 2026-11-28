# Melam: system architecture (project)

> **Frozen.** `blueprint/BASELINE.lock` lists this file, so it changes only through an ACR
> (`docs/method.md`, "Architecture changes"). The baseline version and its approval come from
> `python -m melam.guard status`. Machine-readable twin: `architecture.toml`, view `system`.

## What Melam is

A small, stdlib-only Python tool, packaged later as a Claude Code plugin. It turns an approved
architecture into a computed, parallel plan. It keeps that architecture frozen. It keeps every
mirror generated rather than hand-edited. **It does not run agents itself:** Claude Code
(or another executor) runs the lanes, and Melam gives them their briefs and checks their output.

## Context

```mermaid
flowchart LR
  R([Roshan]) -->|approves by merging| GH[(GitHub: PRs, CI, rulesets)]
  R -->|reads, steers| CT[[Control tower artifact]]
  CO[Coordinator session] -->|melam plan / brief / sync| M{{Melam CLI}}
  M -->|briefs| L1[Lane sessions / subagents]
  L1 -->|one PR per WP| GH
  M -->|sync at wave end| J[(Jira)]
  M -->|sync at wave end| C[(Confluence)]
  M -->|publish| CT
  G[[Baseline + merge guard]] -. blocks .-> L1
  G -. blocks .-> CO
  GH -->|arch-verify| G
```

## Components

Each component has one job, a stable interface (its contracts) and its own path prefix. Its LLD
is in `blueprint/components/`.

| ID | Component | Job | Owns | Provides / uses |
|---|---|---|---|---|
| C01 | blueprint | Load and validate `work.toml`, `architecture.toml` and `melam.toml` | `melam/blueprint/` | provides K1, K5 |
| C02 | plan | Waves (Kahn layers), critical path, width, `owns` conflicts, ETA; writes ROADMAP (text rendered by C03) | `melam/plan/` | uses K1, provides K2 |
| C03 | render | Markdown, Mermaid and SVG views of the plan, the architecture and the graph | `melam/render/` | uses K1, K2, K7 |
| C04 | events | Append-only `.melam/events.jsonl` and the state folded from it | `melam/events/` | provides K3 |
| C05 | lanes | Lane briefs, the report line, merge cards, merge order, the decision inbox, executor adapters | `melam/lanes/` | uses K1–K4, provides K4 |
| C06 | gates | Gate nodes, ACR helper, baseline lock, guard hook, `arch-verify` | `melam/guard/` (frozen), `melam/acr/` | provides K8 |
| C07 | mirrors | Jira, Confluence, ROADMAP and control-tower sync; idempotent | `melam/mirrors/` | uses K1, K3, K5 |
| C08 | brief | Resume brief at session start (30 lines or fewer) | `melam/brief/` | uses K3, K5 |
| C09 | retro | Metrics and retrospective from events, git and GitHub | `melam/retro/` | uses K3 |
| C10 | surface | The `melam` CLI and, later, the plugin's skills, commands and hooks | `melam/cli.py`, `plugin/` | provides K6 |
| C11 | graph | Builds and queries the project knowledge graph | `melam/graph/` | provides K7 |
| C12 | adopt | Discovers an existing project's as-is architecture and writes a drift report | `melam/adopt/` | uses K1, K7 |

## Key flows

1. **Inception → baseline.**
   1. Write the architecture trio and the contracts.
   2. Write the LLD and `work.toml`.
   3. `melam check`: parse, references, cycles, `owns`.
   4. Mirrors push to Jira and Confluence.
   5. The control tower is published.
   6. Roshan merges the Inception PR, which puts ARCH-1.0 in force.
2. **A wave.**
   1. `melam plan` lists the ready WPs.
   2. The coordinator starts one lane per WP, at most `lanes.max` at a time.
   3. Each lane opens one PR.
   4. Melam writes its merge card.
   5. Roshan merges, as PRs arrive or in one sitting.
   6. The other lanes rebase.
   7. At wave end, `melam sync` rebuilds every mirror.
3. **ACR.**
   1. The guard blocks an edit to a frozen file.
   2. The lane opens `acr/ACR-NNN-*` with the change, the impact and a version bump.
   3. Affected lanes pause.
   4. Roshan merges (approved) or closes (rejected).
   5. Tag, republish and rebase.
4. **Adopt** (an existing project).
   1. Discover, read-only.
   2. Drift report.
   3. G-truth.
   4. The corrected as-is becomes ARCH-1.0.
   5. Plan only the delta.

## Data

| Where | What | Committed? |
|---|---|---|
| `blueprint/` | Architecture, contracts, LLD, `work.toml`, ACRs, `BASELINE.lock` | yes |
| `melam.toml` | Project settings (K5): tier, lanes, merge mode, Jira and Confluence **keys only** | yes |
| `.melam/events.jsonl` | Append-only WP events (K3) | no (local state) |
| `.melam/graph.json` | Generated knowledge graph (K7) | no (generated) |
| `.melam/jira-map.json` | WP → Jira key map that keeps the mirror idempotent | no |
| `.melam/brief.md`, `.melam/control-tower.html` | Generated resume brief and control-tower source | no |
| `.env` | `JIRA_SITE_URL`, `JIRA_EMAIL`, `JIRA_API_TOKEN` | **never** |

## Quality attributes

- **Fail closed.** If the guard cannot read the lock or the branch, it blocks the edit. A mirror
  that cannot reach Atlassian exits non-zero with one plain line and no traceback.
- **Idempotent.** Running any sync twice changes nothing the second time.
- **No secrets or real hostnames in git.** gitleaks runs in the pre-commit hook and in CI. Docs cite
  `$JIRA_SITE_URL`, never its value.
- **Stdlib only** at runtime, so the plugin installs anywhere Claude Code and Python 3.11 run.
  Dev tools (pytest, ruff, mypy) come through uv.
- **Windows first.** Every command works in Git Bash and PowerShell on Windows 11.
- **Executor-agnostic.** Briefs, merge cards, the lock and the CI checks do not depend on who runs
  the lanes.

## Non-goals

- Running or hosting agents (Claude Code, Projects or Scion do that).
- An IDE or an editor extension.
- Merging anything. Roshan merges every PR.
- Replacing Jira or Confluence. They are mirrors; the repo is the source.
