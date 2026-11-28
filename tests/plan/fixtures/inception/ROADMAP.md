# Melam roadmap

> **Generated** from `blueprint/work.toml` and `.melam/events.jsonl` by
> `scripts/dev/scratch_check.py --write` (replaced by `melam plan --write` in WP-10).
> Never edit by hand: change `work.toml` and regenerate. Waves are Kahn layers over
> `needs`; the critical path is weighted S=1, M=2, L=3, gate=0 (contract K2).

- **Critical path:** WP-01 → WP-02 → WP-03 → WP-06 → WP-08 → G1 → WP-10 → WP-14 → WP-20 → G2
- **Width:** 5 work packages at most in one wave
- **ETA:** 33 h of lane time with 4 lanes (S=1 h, M=3 h, L=6 h until velocity is measured)
- **Ready now:** WP-07, WP-10, WP-11, WP-12, WP-13

## Stage 1: Inception

| Wave | Item | Title | Needs | Size | Risk | Lane | State |
|---|---|---|---|---|---|---|---|
| 1 | WP-00 | Kaval retrospective, every number reproducible | — | M | low | subagent | done |
| 1 | WP-01 | Method and architecture trio (project, platform, DevOps) | — | L | high | main | done |
| 2 | WP-02 | Contracts K1-K8 | WP-01 | M | high | main | done |
| 3 | WP-03 | Low-level design C01-C06 | WP-02 | M | low | subagent | done |
| 3 | WP-04 | Low-level design C07-C12 | WP-02 | M | low | subagent | done |
| 3 | WP-05 | Mirror seed: Jira and Confluence push ported from Kaval | WP-02 | L | high | subagent | done |
| 3 | WP-09 | Baseline and merge guard v0 | WP-02 | L | high | subagent | done |
| 4 | WP-06 | Work graph, ROADMAP, project docs and the plan-layer graph | WP-03, WP-04 | M | low | main | done |
| 5 | WP-08 | Control tower v0 (artifact) | WP-00, WP-06 | M | low | main | done |
| 6 | **G1** | Inception approved: Roshan merges PR #1 (ARCH-1.0 and scope freeze) | WP-08, WP-09 | gate | — | Roshan | passed |

## Stage 2: Core

| Wave | Item | Title | Needs | Size | Risk | Lane | State |
|---|---|---|---|---|---|---|---|
| 7 | WP-07 | First Jira and Confluence push (on Roshan's go) | G1, WP-05 | S | high | main | todo |
| 7 | WP-10 | Plan engine: loader, wave calculator, ROADMAP and Mermaid render, CLI entry | G1 | L | low | session | todo |
| 7 | WP-11 | Baseline in CI: arch-verify workflow, main ruleset, melam acr | G1 | M | high | session | todo |
| 7 | WP-12 | melam sync: Jira, Confluence and ROADMAP mirrors | G1, WP-05 | M | high | session | todo |
| 7 | WP-13 | Events and metrics: melam event, status, retro | G1 | M | low | session | todo |
| 8 | WP-14 | Lanes: briefs, merge cards, merge order and the decision inbox | WP-10, WP-13 | L | high | session | todo |
| 8 | WP-15 | Resume brief | WP-13 | S | low | subagent | todo |
| 9 | WP-20 | Pilot: a live project's Phase 1 in Adopt mode, by hand, measured | WP-11, WP-12, WP-14 | L | high | main | todo |
| 10 | **G2** | Checkpoint: Roshan picks Stage 3 items from the pilot numbers | WP-20 | gate | — | Roshan | todo |

## Stage 3: built only if picked at G2

Designed in `docs/method.md` and the LLDs; each becomes work packages only when Roshan
picks it at G2 from the pilot's numbers: knowledge-graph code, decisions, delivery and
runtime layers with their queries; automated `melam adopt` plus a read-only Kaval
discovery; the control-tower generator and canvas export; plugin packaging into
`skill market`; Claude Code Projects as an executor; a Scion spike on a Linux host.
