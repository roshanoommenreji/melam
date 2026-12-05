# The Melam method

Melam (മേളം, "the ensemble") is how Roshan's projects get built with Claude Code: architecture
first, a computed plan, independent work in parallel lanes, and one person who approves what
lands. In a Kerala melam dozens of drummers play in parallel and one lead keeps time. That is
the shape.

**Why it exists:**
- Kaval v1 beat its calendar plan but took about 234 h of effort, roughly twice the planned hours.
- About two thirds of its work was paperwork, release records and plumbing rather than features:
  65% of its 464 PRs were not feat, fix or infra; 66% of its commits touched docs; and each story
  touched about 14 places.
- One session ran from 2026-08-19 to 2026-11-12 through 755 context compactions.

See `docs/retro/2026-11-23-kaval-retrospective.md`. Every rule below answers one of those
findings.

## The rules on one screen

1. **Architecture first.** Write the project, platform and DevOps architecture and the contracts
   before any code. Once Roshan approves them they are **frozen**.
2. **Freeze means freeze.** A frozen file changes only through an Architecture Change Request
   (ACR). An ACR is approved only when Roshan merges its PR.
3. **The plan is computed.** Waves, the critical path and conflicts come from `blueprint/work.toml`,
   not from judgement.
4. **Contracts make work parallel.** Two work packages that meet only at a frozen contract run at
   the same time.
5. **One work package, one lane, one PR.** The PR carries its own proof. There are no follow-up
   "record" PRs.
6. **Roshan merges every PR**, as each one arrives or in one sitting. Claude never merges.
7. **Mirrors are generated, never hand-edited.** ROADMAP, journal, Jira, Confluence and the
   control tower are rebuilt from the repo at the end of each wave.
8. **Lean by default.** Each work package's DoD is four items (below). `course` mode adds teaching
   docs once per milestone.
9. **Short sessions.** One lane works on one work package, and a resume brief replaces
   re-explaining.
10. **Scope freezes with the baseline.** A new idea goes to the vault inbox and is not planned
    until the milestone ships.

## Two ways in

| Step | START (from scratch) | ADOPT (live, or mid-build) |
|---|---|---|
| 0 Intake | Goals, users, limits (budget, cloud), tier, merge mode, Jira/Confluence keys | The change wanted next, what is live, what is in flight (open PRs, branches, tickets), freeze windows |
| 1 Truth | Write `blueprint/`: architecture trio, then contracts, then LLD, then ADRs for real choices | Discover the as-is architecture (read-only): code and imports, git hotspots, ADRs, specs, `architecture.toml`, Jira, open PRs, tests, what runs where. Then a drift report |
| Gate | G-plan | **G-truth**: Roshan corrects the discovered map (about 15 min), then G-plan |
| Baseline | ARCH-1.0 is the approved design | ARCH-1.0 is the corrected as-is. Live contracts are frozen from day one |
| 2 Plan | Work packages for the whole system | **Only the delta.** Characterisation tests come first; in-flight PRs and tickets are imported, not duplicated; the project keeps its own docs and DoD unless Roshan switches them |
| 3 Build | Wave 1 is a walking skeleton (repo, CI, contract fakes), then lanes | Lanes on the as-is graph. `owns` follows the files that change together. A staging train every wave |
| 4 Operate | One staging train per wave; prod has its own gate | The same, plus a rollback plan per release |

Adopt is done by hand first (the pilot project's Phase 1). It is automated (`melam adopt`) only if
the pilot shows it is worth it.

Adopt guidance:
- Skip co-change clustering below about 200 commits. There is too little history to trust it.
- Start interface contracts looser. Tighten them only after the first full implementation is stable.
- Frozen files of an Adopt project change only on that project's `acr/` branch. A script written
  to write frozen paths is not an allowed work-around, because the guard hook cannot see its
  writes.

## The blueprint

```
blueprint/
  architecture/   system.md  platform.md  devops.md  architecture.toml   ← FROZEN after approval
  contracts/      K1 … Kn                                                 ← FROZEN after approval
  BASELINE.lock   version + sha256 of every frozen file                   ← FROZEN
  components/     C01 … Cn low-level design                               free
  work.toml       work packages and gates                                 free (scope freezes at G-plan)
  changes/        ACR-NNN-*.md                                            created on acr/* branches
```

- **What is frozen** is exactly what the `BASELINE.lock` on `main` lists. Nothing is frozen until
  the first lock reaches `main`, which happens when Roshan merges the Inception PR.
- **LLD, code, tests and docs** stay free. They change through normal work packages.

## Work packages and waves

A work package (WP) is one reviewable change. In `work.toml` (contract K1) each one has:

| Field | Meaning |
|---|---|
| `id`, `title` | `WP-07`, "first Jira/Confluence push" |
| `needs` | the WPs, gates or contracts that must be done first |
| `owns` | path prefixes it may change. Two WPs in one wave never own the same path, and no WP owns a frozen path |
| `size` | S, M or L |
| `risk` | `low` or `high`. High means security, infra, prod or a frozen contract nearby. It shows on the merge card |
| `lane` | `subagent`, `session`, `main` (the coordinator does it itself) or `any` |
| `ac` | the acceptance criteria, each one provable |

Gates are nodes too: a WP can need `G1`.

**Waves are computed (contract K2):**
- a wave is every WP whose needs are all met (a Kahn layer);
- the critical path is the longest chain;
- width is the most WPs in one wave;
- conflicts are WPs in the same wave whose `owns` overlap;
- the ETA uses measured velocity and `lanes.max`.

`ROADMAP.md` is generated from this. Until the plan engine exists, it is derived by hand and
checked by a script.

**Why contracts make work parallel:** if WP-A builds an API and WP-B calls it, B needs A, unless the
API's shape is a frozen contract. Then B builds against the contract (with a fake) and both run in
the same wave. That is why contracts are frozen along with the architecture.

## Lanes and executors

A lane runs one WP from a generated brief (contract K4). The brief holds the contracts, the
acceptance criteria, the tests to write, the `owns` list and the DoD, never the full code. The lane
works on branch `wp/<id>-<slug>` in its own worktree and reports with one line:
`WP-07: pr-open — #12 Jira/Confluence push, 14 tests`.

| Executor | When to use it |
|---|---|
| **Native Claude Code** (default) | `claude --bg -n <wp>` background sessions, or subagents with `isolation: worktree`. Watch them in Agent View (`claude agents`); they talk through `SendMessage`. Runs on the laptop with every skill, hook and plugin. |
| Claude Code Projects | Cloud threads that keep working with the laptop closed, steered from the phone. Optional, once access is confirmed. Cloud threads ignore local hooks, so the freeze is also enforced in CI. |
| Scion (Google, alpha) | Containerised agents from several vendors, on a Linux host only. A possible spike later, not a dependency. |

Melam's outputs (briefs, merge cards, baseline, CI checks, mirrors) are the same for every
executor, so an executor can be swapped without redesign.

Inside a lane the superpowers discipline applies: tests first, verify before claiming done, and
request review on anything risky.

## Gates

| Gate | Who | When | How |
|---|---|---|---|
| G-plan | Roshan | End of Inception | Merges the Inception PR: baseline ARCH-1.0 plus scope freeze |
| G-truth | Roshan | Adopt mode, after discovery | Corrects the derived map, then G-plan |
| G-merge | Roshan | Every PR | Merges from the merge card, as PRs arrive or in one sitting. Never automatic |
| G-arch | Roshan | Any change to a frozen file | Merges the ACR's own PR (below) |
| G-live | Roshan | Once per wave | One "go" for one staging train that proves the whole wave |
| G-prod | Roshan | Each production change | Its own "go", with the plan shown first (Kaval's rule, kept) |

**Merge card** (one per PR):
- each acceptance criterion with its evidence (test name or command output);
- CI result;
- files touched against `owns`;
- risk;
- the knowledge graph's impact list;
- open PRs it conflicts with;
- the suggested merge order.

After each merge the other open lane PRs are rebased.

**Live-gate rule.** An agent may run a live gate's lab only on Roshan's explicit go, given in the
same session as the run. The evidence names who ran it. Fabricated or unrun output is always
refused.

## Architecture changes (ACR)

1. A lane tries to edit a frozen file. The baseline guard blocks it and says how to file an ACR.
   The lane marks its WP `blocked`.
2. On branch `acr/ACR-NNN-<slug>` the lane commits three things:
   - `blueprint/changes/ACR-NNN-<slug>.md`: why, the change, alternatives, the impact (from the
     graph), affected WPs and lanes, migration and rollback;
   - the change itself;
   - the new `BASELINE.lock`, with the version bumped. Minor (1.0 → 1.1) is additive; major
     (→ 2.0) breaks something.
3. Lanes whose WPs appear in the impact list pause. The rest carry on.
4. Roshan sees a red merge card with before and after. **Merging approves; closing rejects.** ACRs
   land between waves unless he marks one urgent.
5. Then the version is tagged `arch-vX.Y`, Confluence and the control tower are republished, the
   paused lanes rebase and resume, and the decision is recorded.

**Enforcement has four layers:**
1. A `PreToolUse` hook blocks edits to frozen files outside `acr/*`, and blocks Claude from merging
   or pushing to `main`.
2. A git `pre-commit` hook applies the same rules.
3. The required CI check `arch-verify` is the layer every executor respects, including cloud ones.
4. Roshan's merge.

## Mirrors

| Mirror | Built from | When |
|---|---|---|
| `ROADMAP.md` | `work.toml` + events | end of each wave |
| Jira (an epic per stage, a story per WP labelled with its wave, links from `needs`) | `work.toml` + events | end of each wave |
| Confluence (method, retro, architecture baseline, contracts, LLD) | repo Markdown | end of each wave, and after each ACR |
| Control tower (artifact) | the graph + events | end of each wave |
| Vault project note | hand-written pointer, at most 40 lines | session wrap-up |

A lane never edits a mirror. A second sync with no changes must change nothing.

## Ceremony tiers

**`lean`** (default). A WP is Done when:
1. every acceptance criterion has its evidence in the PR;
2. tests were written first and CI is green;
3. only files inside `owns` changed;
4. there is an ADR if, and only if, a decision with real alternatives was made.

**`course`** adds a lab and a learn page **per milestone**, written from the PRs' evidence. Use it
when the project is meant to teach.

## The knowledge graph

`.melam/graph.json` (contract K7) is generated and never hand-edited. It holds five layers: plan,
code, decisions, delivery and runtime. Every edge says where it came from: `authored`, or
`derived` with a confidence, plus a pointer such as `file:line`, `KEY-n` or `#PR`. It answers:

| Query | Answers |
|---|---|
| `impact <node>` | what is affected if this changes |
| `ready` | which WPs can start |
| `conflicts <wave>` | shared `owns`, and files git shows changing together |
| `coverage` | requirements with no test, modules with no owner |
| `why <node>` | the decisions behind it |
| `drift` | where docs and code disagree |

Claude asks the graph instead of re-reading files.

## Metrics and targets

The event log (contract K3) records each WP's states, so `melam retro` can measure the next
project instead of reconstructing it. Pilot targets, from the Kaval retrospective:

| Metric | Target |
|---|---|
| PRs per work package | ≤ 1.2 |
| Sync points per work package | ≤ 4 |
| Docs-only commits | ≤ 10% |
| Hand edits to generated files | 0 |
| Baseline changes without an ACR | 0 |
| Lanes busy, on average, during Construction | ≥ 2 |
| Median time for one merge decision (the gap between consecutive merges in one sitting) | ≤ 2 min |

In Adopt mode the docs-only metric splits into two phases. The overhead phase is the setup work
(discovery, the drift report, characterisation tests). The construction phase is the build waves.
Measure and report them separately.

## Worked example: one ACR end to end

A pilot lane building "order queries" finds that the frozen `order_event` contract
needs an optional `source` field.

1. The guard blocks its edit to `blueprint/contracts/K-events.md`.
2. The lane opens `acr/ACR-007-order-event-source`. The impact list shows two WPs reading
   `order_event`; one of them is running, so it pauses. The bump is ARCH-1.6 → 1.7, minor and
   additive.
3. Roshan's merge card shows the old and new field list and the two affected WPs. He merges.
4. The version is tagged `arch-v1.7`, Confluence's baseline page is republished, the paused lane
   rebases and resumes, and the decision is logged.
