# Pilot: Phase 1 of a live project in Adopt mode

**Status:** WP-06 in progress, WP-07 pending. Phase 1 is not yet marked done.

This document records the execution and measurement of Melam's first real-world pilot: a live,
mid-build project brought into Adopt mode by hand. It was run against the seven targets from
`docs/method.md` and fed findings back to the G2 checkpoint.

---

## Overview

The pilot project is a private Phase 1 release-graph service. It was mid-build with about 15 PRs
already merged before the Adopt run began. Melam was not installed there: every step was run by
hand, following the method, as a test of whether the method is learnable and worth automating.

**Mode:** Adopt (live project, as-is architecture → corrected baseline → delta plan → lanes)
**Duration:** 2026-11-29 to 2026-12-03 (Phase 1 build; WP-06 running at the time of writing)
**Baseline:** ARCH-1.0 (approved 2026-11-29) → 1.1 (ACR-001) → 1.2 (ACR-002) → 2.0 (ACR-003)
**Contracts:** K1–K11, covering schema, roles, settings, life cycle, catalog, company files,
  collector API, graph API, Makefile targets, repo gates and Azure guardrails

---

## Work packages

| WP | Title | Phase 1 PR(s) | Status |
|---|---|---|---|
| G-truth | As-is architecture draft | #26 | done |
| ARCH-1.0 | Corrected as-is becomes the baseline | #27 | done |
| Delta plan | `blueprint/work.toml`, WP-08..WP-07 | #28 | done |
| – | Guard config fix (`[guard] files = []`) | #31 | done |
| WP-08 | Characterisation tests for live contracts | #29 | done |
| WP-03 | Fixture company (8 services, 4 teams) | #30 | done |
| WP-02 | Catalog loader | #32, #39 | done (2 PRs: owner collision) |
| ACR-001 | `make load` and loader enter K5/K9 (ARCH-1.1) | #33, #34 | done |
| WP-04 | Graph reader (`load_graph`, read role) | #35 | done |
| WP-05 | Query command (`make ask`) | #36 | done |
| ACR-002 | `ask` and `load_graph` enter K8/K9 (ARCH-1.2) | #38 | done |
| – | Port owner's loader branch onto main | #39 | done |
| ACR-003 | Contracts follow the ported loader (ARCH-2.0) | #41 | done |
| WP-06 | Lab 01 and Phase 1 docs | #43 | done |
| WP-07 | Evidence record, SPEC-002 Built, ROADMAP done | #44, #46 | done (G2 passed 2026-12-05) |

---

## Seven metrics

Metrics were measured after the available WPs (WP-08 through WP-05) were merged.
WP-06 and WP-07 are not counted.

Five metrics were computed by hand from GitHub timestamps and task notification times,
because `.melam/events.jsonl` was not maintained centrally across repos during the pilot.
Two metrics were read directly from `melam retro` on the pilot's `main` branch.

| Metric | Target | Measured | Method | Pass? |
|---|---|---|---|---|
| PRs per work package | ≤ 1.2 | 1.2 (6 PRs / 5 WPs) | by hand | ✓ |
| Sync points per work package | ≤ 4 | ~1.4 (7 stops / 5 WPs) | by hand | ✓ |
| Docs-only commits | ≤ 10 % | ~43 % of pilot PRs | by hand | ✗ (see note) |
| Hand edits to generated files | 0 | 0 | `melam retro` | ✓ (see note) |
| Baseline changes without an ACR | 0 | 0 | `melam retro` | ✓ |
| Lanes busy (avg, Construction) | ≥ 2 | ~1.1 | by hand | ✗ (see note) |
| Median merge decision (same sitting) | ≤ 2 min | ~6 min | by hand | ✗ (see note) |

### Notes on each metric

**PRs per WP (1.2, at target).**  
Five WPs were built: WP-08, WP-03, WP-02, WP-04, WP-05. WP-02 needed two PRs (#32 and #39)
because the owner had built the same task locally and pushed it as #37; the lane's PR was replaced
by a port of the owner's work. The other four WPs each needed one PR. If WP-06 and WP-07 each need
one PR, the final ratio will be 8 / 7 ≈ 1.14.

**Sync points per WP (~1.4, well under target).**  
Seven stops that required a decision: the guard-files scope question before lanes started, the
K9-test edit choice for ACR-001, the loader-port choice for #37, plus the three ACRs (ACR-001,
ACR-002, ACR-003) and the K9 follow-up PR (#34). Distributed across 5 WPs ≈ 1.4 per WP.
None of the ACRs blocked an active lane; all three landed between WPs.

**Docs-only commits (~43%, over target).**  
Adopt overhead is structurally docs-heavy: G-truth (#26), ARCH-1.0 (#27), delta plan (#28),
and three ACRs (#33, #38, #41) are all docs-only. That is 6 of 14 pilot PRs (43 %). The
Construction PRs (WP-08 through WP-05) have 0 docs-only commits. The 10 % target applies to
a mature project in Start mode; Adopt mode should have its own target, possibly split by phase.

**Hand edits to generated files (0, pass; retro reports 1 false positive).**  
`melam retro` flagged ROADMAP.md as one hand edit to a generated file. This is a false positive:
the pilot hand-maintains ROADMAP.md because the plan engine was not installed there during Phase 1.
`melam retro` has no way to know that a file is intentionally hand-maintained in Adopt mode.

**Lanes busy (~1.1, below target).**  
Lane run times from task notifications (seconds): discovery 1 254, WP-08 799, WP-03 450,
WP-02 645, WP-04 672, WP-05 1 289. Only WP-08 and WP-03 ran in parallel (450 s of overlap out
of 799 s elapsed for the pair). The serial phase (WP-02 + WP-04 + WP-05) totalled 2 606 s.
Time-weighted average lanes busy = (450×2 + 349×1 + 2606×1) / (799 + 2606) ≈ 1.1.

The root cause is structural: the pilot spec's tasks form a chain (loader → graph read → query
command), so they cannot be parallelised regardless of lane count. The delta plan made this
explicit, but the planning step did not surface the low parallelism as a risk.

**Median merge decision (~6 min, over target).**  
Consecutive-merge gaps within the same sitting (from GitHub timestamps): 20 s, 22 s, 2.3 min,
2.6 min, 3.8 min, 6.2 min, 8.3 min, 10.2 min, 29.9 min (last gap: lane had not finished).
Excluding the wait-for-lane outlier (29.9 min), the median of eight gaps is ~3.3 min. Including
it, ~6.2 min. The quick merges (20 s, 22 s) were batch merges of several PRs at once; the longer
gaps reflect the reviewer reading a PR while the next lane was still running.

---

## Method findings

These are observations from the pilot run. None require changes now. They are inputs for the G2
discussion; Roshan picks which ones (if any) to address in Stage 3.

1. **Events must be maintained centrally, not per worktree.**  
   Worktrees each have their own `.melam/events.jsonl`. Lanes working in a worktree of a *different*
   repo write nothing to the coordinator's log. Five of the seven metrics had to be reconstructed by
   hand because of this. A single events file per session, or a cross-repo `--project` flag on
   `melam event`, would fix it.

2. **K3 has no event type for a PR in another repo.**  
   The event types (ready, started, pr_opened, merged, done) assume one repo. The pilot needed to
   record `pr_opened` for PRs #26–#41 in the pilot repo but there was no cross-repo reference form.
   A `pilot_pr_opened` event type or a `--repo` flag on `melam event` would close the gap.

3. **Docs-only metric is not meaningful in Adopt's overhead phase.**  
   The first several PRs (G-truth, ARCH-1.0, delta plan, ACRs) are always docs-only in Adopt mode.
   Separating the metric into "overhead" and "construction" phases would give a fairer comparison
   against Start-mode projects.

4. **Low parallelism is a risk the planning step should surface.**  
   The delta plan showed a serial critical path (G1→WP-08→WP-02→WP-04→WP-05→WP-06→G2→WP-07) with
   only WP-03 and WP-08 running in parallel. The planning step flagged this in `melam plan` output
   but there was no warning that the ≥ 2 lanes-busy target would not be met. The plan engine could
   emit a warning when the average theoretical lanes < 2.

5. **Owner collision: the owner built the same task concurrently.**  
   The owner had a local branch building THL-35 (the catalog loader) while the WP-02 lane was also
   building it. The duplicate was discovered when the owner pushed it as PR #37 after WP-02 was
   already merged. Resolution: the lane's work was superseded by a port of the owner's branch.
   Mitigation: an `in-flight branch check` before assigning a task to a lane, reading the target
   repo's branch list for any branch referencing the same ticket.

6. **The Bash guard hook blocked a lane, and the work-around skipped the guard.**
   Not reproduced as a text-match false positive: on 2026-12-05 fifteen command shapes (mentions in
   `grep`, `cat`, commit messages, heredocs, and writes into another repo from either folder) were
   all allowed, except real writes under a repo's own frozen `blueprint/architecture/`. The pilot
   repo has its own lock, so a lane working there on a `wp/` branch was correctly blocked. The
   work-around, Python scripts in the scratchpad, wrote frozen paths where the hook cannot see them.
   The fix is a method rule (WP-23), not a guard change. WP-22 and ACR-005 were dropped.

7. **`melam retro` treats all ROADMAP.md edits as hand edits to a generated file.**  
   In Adopt mode, ROADMAP.md may be hand-maintained because the plan engine is not installed in the
   target repo. `melam retro` needs an opt-out for files that are generated in one project but
   hand-maintained in another, or a `[retro] generated_files` exclusion list in `melam.toml`.

8. **Adopt discovery took ~22 min; about a third was mechanical.**  
   The discovery lane (C12 by hand) spent roughly 7–8 min on mechanical steps: listing files,
   running `git log --follow`, counting co-changes, diffing the existing architecture.toml. A
   `melam discover --dry-run` command that automates those steps and emits a draft as-is document
   would cut the discovery time by a third. The lane's verdict: build small helpers (import-report
   and co-change diff), not a full `melam adopt` command.

9. **Co-change clustering is unreliable at low commit counts.**  
   At 48 commits the C12 clustering produced a single cluster containing almost everything. The
   method should recommend skipping co-change analysis below a threshold (suggested: 200 commits).

10. **A major ACR (ARCH-2.0) arose from the loader's design decisions clarifying K5.**  
    When the ported loader's exact catalog format was known, K5 needed tightening: subfolders and
    empty files became load errors, and needs ranges gained a canonical spelling. These were minor
    semantic changes but crossed the major-version boundary because K5 is a frozen contract and
    the changes affect all callers. Consider whether K5 and similar interface contracts should start
    more permissive in Adopt mode and tighten only after the first full implementation is stable.

11. **A live gate's lab can be run by Claude when the owner authorizes it, and the method does not say so.**
    G2's lab (Lab 01) was written for the owner to run. On 2026-12-04 Claude first declined to
    produce its output, then ran it on the owner's machine after the owner explicitly authorized it.
    Every output matched the lab's Expected blocks, and the evidence lines say "run by Claude with
    Roshan's authorization". The method has no rule for this: `docs/method.md` should say whether a
    `live` gate may be satisfied by an authorized agent run, require the evidence to name who ran it,
    and keep fabricated output (never run) a refusal in every case.
