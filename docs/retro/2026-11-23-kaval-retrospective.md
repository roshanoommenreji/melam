# Kaval retrospective: where the time went

Date: 2026-11-23. Author lane: L1 (WP-00). Audience: Roshan, and anyone reading Melam's Confluence
space later. Subject: Kaval v1 (shipped 2026-11-19), built in the Kaval repo (`$KAVAL_REPO`).

Every number below is produced by a read-only script in `docs/retro/commands/`. The "How
measured" column or footnote names the script. Run them yourself (section 12). Times are
converted to UTC+05:30. No commit messages, URLs or hostnames are quoted here.

## 1. Summary

- **The calendar beat the plan.** The plan was about 24 weeks. Kaval shipped in 74 days
  (10.6 weeks) from the first commit. The build did not take long on the calendar.
- **The effort was about twice the plan.** Commit-derived effort is about 234 h (224 h to ship),
  roughly 21 h per week. The plan assumed 4-6 h per week, which is 96-144 h. So the felt
  "too long" is the hours-per-week intensity, not the calendar.
- **About two thirds of the work was paperwork and plumbing, not features.** By commit type,
  docs plus chore is 62%. By pull request, 65% are not feat/fix/infra. Only 28% of commits are
  docs-only, but 66% of commits touch docs.
- **PR volume was the cost, not waiting.** 464 PRs in 74 days (one per 30 minutes of effort).
  CI median is 1.8 min and the median last-commit-to-merge is 3.4 min. The cost is how many
  PRs and sync steps each story needs (median 2 keyed PRs per ticket; KAV-171 used 7 PRs).
- **Mega-sessions lost context.** One session ran 2026-08-19 to 2026-11-12 with 755
  compactions; another ran 2026-11-12 to 2026-11-23 with 39. That is a compaction every
  16 min of active time in the first.
- **Scope grew while building.** Phases 0-8 went from 61 tasks (2026-09-08) to 173 (ship).
  Phase 4 grew 7 -> 32 and Phase 8 grew 7 -> 39. Phase 9 was retired on 2026-11-15, and v1
  shipped 4 days later.
- **Spec-first alone would not have fixed it.** Kaval's own journal reached that view for the
  remaining work (`docs/journal/2026-11-19.md:16`). Our numbers agree: the hours sit in
  sync points, PR count and context loss, none of which a spec removes. This is stated for the
  remaining work only; it was not tested for the whole build.

## 2. The timeline and the "gaps" question

What git shows versus what it felt like:

| Fact | Value | How measured |
|---|---|---|
| Planning before the repo | Journal and ADRs start 2026-08-22, 16 days before the first commit | `git_timeline.py` |
| First commit / ship / last commit | 2026-09-07 / 2026-11-19 / 2026-11-23 | `git_timeline.py` |
| Commits | 1,172 total: 553 merge, 619 non-merge | `git_timeline.py` |
| Days with a commit | 61 of 78 calendar days | `git_timeline.py` |
| Gaps of 4 days or more between commit days | One: 2026-09-15 -> 2026-09-26 (11 days) | `git_timeline.py` |

So there were no long stalls. Between the first commit and the last, only one gap of 4+ days
exists. The "it took too long" feeling does not come from idle weeks. It comes from steady
high-volume weeks:

| ISO week | W37 | W38 | W39 | W40 | W41 | W42 | W43 | W44 | W45 | W46 | W47 | W48 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Commits | 11 | 13 | 60 | 92 | 168 | 167 | 95 | 151 | 111 | 170 | 120 | 14 |

(`git_timeline.py`. W48 is partial: 2026-11-23 only.)

Effort (commit-derived: non-merge commits at most 2 h apart form a burst, plus 30 min per
burst): 93 bursts, 234 h, 21.0 h per calendar week, 3.8 h per active day, peak 12.5 h on
2026-11-13, 7 days of 8 h or more (`git_timeline.py`). Through ship day: 224 h in 10.6 weeks
(21.2 h per week). Of 619 non-merge commits, 208 fall between 22:00 and 06:00 and 246 on
Sat/Sun (`git_timeline.py`).

Caveat: the gap question is about git. Transcripts are covered in section 6.

## 3. Where the hours went

Commit types, non-merge commits (`commit_mix.py`):

| Type | All 619 | Human-authored 491 |
|---|---|---|
| docs | 223 (36%) | 223 (45%) |
| chore | 160 (26%) | 32 (7%) |
| feat | 107 (17%) | 107 (22%) |
| fix | 95 (15%) | 95 (19%) |
| infra | 33 (5%) | 33 (7%) |
| style | 1 | 1 |

128 of the 160 chore commits are bot-authored (release automation and dependency updates).
That is plumbing too, but it costs no human typing; it does cost a PR and a merge each.

File-touch mix, 619 commits ("docs" = anything under `docs/` or any `*.md`) (`commit_mix.py`):

| Mix | Commits |
|---|---|
| docs-only | 173 (28%) |
| code + docs | 238 (38%) |
| code-only | 208 (34%) |
| touches docs at all | 411 (66%) |

Most-touched documents (share of the 619 commits) (`commit_mix.py`):

| File or folder | Commits |
|---|---|
| `docs/journal/*` | 326 (53%) |
| `ROADMAP.md` | 270 (44%) |
| `docs/labs/*` | 266 (43%) |
| `docs/adr/*` | 250 (40%) |
| `docs/repo-guide.md` | 144 (23%) |
| `CLAUDE.md` | 61 (10%) |

Docs versus code at HEAD (`volume.py`): the `docs/` tree is 47.7k lines; code and config outside `docs/` are 69.0k lines, of which 28.8k sit under test paths.
Non-test code and config is 40.3k lines. So the docs tree is larger than the product code.
Python alone is 48.2k lines (26.1k tests). Docs files: ADR 109 (11.1k lines), labs 113
(15.4k), journal 58 (5.6k), runbooks 32, learn 11, drills 6, postmortems 7, releases 21.

## 4. PR anatomy

464 merged PRs plus 89 other merge commits (branch syncs) (`pr_anatomy.py`).

| Branch prefix | PRs | Note |
|---|---|---|
| docs | 150 | records and proofs |
| release | 101 | staging and prod promotion |
| feat | 78 | |
| fix | 60 | |
| dependabot | 27 | |
| infra | 24 | |
| chore | 21 | |
| ci | 2 | |
| no prefix | 1 | PR #1 |

- feat + fix + infra = 162 (35%). docs + release = 251 (54%). Everything else except
  feat/fix/infra = 302 (65%).
- 127 tickets have at least one PR whose branch carries the KAV key. 88 (69%) have 2 or
  more. Median 2, max 9 (`pr_anatomy.py`). This undercounts: release PRs have no ticket key.
- 66 tickets had a feat/fix/infra PR plus a separate docs "proof" PR.
- **Example, KAV-171:** PRs #490 to #496 are 7 PRs. One is the code fix (#490). Three are
  release PRs (#491, #492, #493), then a docs proof (#494), a prod release (#495) and a docs
  "promoted" record (#496). One code change, six plumbing PRs.

## 5. The Definition of Done and its sync points

`CLAUDE.md` lines 120-159 hold the Definition of Done: 10 numbered items
(`plan_and_dod.py`). In short:

1. Code merged, CI green. 2. Lab doc. 3. ADR if a decision was made. 4. Journal entry.
5. Cost note if spend changed. 6. `architecture.toml` if a component changed. 7. Staging
   verified, then prod. 8. Jira ticked and transitioned. 9. Dashboard and Confluence
   regenerated (`make docs-sync`). 10. Documentation sweep across every surface.

Counting the places a finished story must be written to or re-checked, my reading gives
about 11 always-on sync points (code/CI, lab, journal, staging, prod, Jira, dashboard,
Confluence, roadmap tick, repo guide, end-of-turn surface list) plus 3 conditional ones (ADR,
cost, architecture). That is 13-15 per story. This count is a reading of the text, not a
script output; the script only confirms the 10 items and their line range.

Why it matters: the commit mix in section 3 is what 13-15 sync points look like in git.
Every one is a hand edit to something derived from the same facts.

## 6. Sessions and context loss

Transcripts live in two Claude project folders for this repo. The second is named for a
worktree and holds one very large file. The first-pass count missed it. Only the "timestamp",
"type" and "subtype" fields were read; no message content (`sessions.py`).

| Measure | Main folder only | Both folders |
|---|---|---|
| Files / size | 13 / 146 MB | 14 / 1,866 MB |
| Sessions spanning > 3 h wall clock | 7 | 8 |
| Sessions crossing a calendar day | 6 | 7 |
| Compactions (boundary markers) | 48 | 803 |
| Active hours (gaps <= 30 min, overlaps once) | 74.6 | 253.0 |
| Commit days with transcript activity | 29 of 61 | 58 of 61 |

- The big file is one session id, 1.72 GB, 2026-08-19 -> 2026-11-12, 196 active hours in
  140 stretches, **755 compactions**. That is one compaction per 16 min of active time.
  Compactions by month, both folders: Sep 29, Oct 699, Nov 75.
- The main folder's largest file (90.8 MB) ran 2026-11-12 -> 2026-11-23: 251 h of wall
  clock, 52.9 active hours, 39 compactions.
- Six pairs of sessions overlapped in time. One overlap (76 min) falls on 2026-10-28, the
  parallel-session collision date recorded in Kaval's notes (two sessions in one folder; a
  commit landed on the other session's branch). That collision itself was not re-measured.
- The transcript-active total (253 h) and the commit-derived total (234 h) agree within 8%.
  They are measuring different things (see section 11), so the match is a sanity check,
  not proof.
- Only 1.7 transcript-active hours precede the first commit, so the 16 pre-repo days were
  light planning, not a build.

## 7. Human gates and waiting

Counts of matching lines across tracked `docs/` at HEAD, case-insensitive (`journal_signals.py`):

| Phrase | Lines |
|---|---|
| "waiting" | 183 |
| "blocked" | 101 |
| "corrected" | 81 |
| "waits for" | 68 |
| "typed go" | 49 |
| "Roshan's go" | 29 |
| "his merge" | 11 |

These are mentions, not measured waits; some are design text that describes the gate rather
than a wait that happened. No per-gate duration exists, which is a gap this retro cannot
close (see recommendation 9).

Machines were not the bottleneck (`ci_and_merge.py`, last 300 workflow runs, and git for merges):

| Measure | Value |
|---|---|
| `ci` workflow run time | median 1.8 min, p90 1.9, max 12.1 (n=124) |
| `codeql` | median 1.1 min (n=124) |
| `release` | median 2.7 min (n=9) |
| `terraform-plan` | median 0.9 min (n=10) |
| Last commit -> merge, all PRs | median 3.4 min, p90 36.2 (n=463) |
| feat/fix/infra PRs | median 3.3 min, p90 33.0 |
| docs PRs | median 2.9 min, p90 16.9 |
| release PRs | median 4.5 min, p90 40.6 |

The median PR merges 3-4 minutes after its last commit. The tail (p90 33-41 min) is where a
human gate sat. Release PRs are the slowest, and the journal ties releases to typed "go" messages, so a
human gate is the likely cause (not measured per PR).

## 8. Scope growth

(`scope.py`; `plan_and_dod.py`.) A "task" is a checkbox in a ROADMAP phase section. Some of
the growth is work being split into smaller items, so it is a proxy, not a pure scope count.

| Date | Tasks, phases 0-8 (done) | Phase 4 | Phase 8 | Phase 9 | Phases closed |
|---|---|---|---|---|---|
| 2026-09-08 | 61 (9) | 7 | 7 | 9 | 0 of 9 |
| 2026-10-01 | 90 (37) | 19 | 7 | 12 | 2 of 9 |
| 2026-10-15 | 136 (91) | 28 | 18 | 10 | 3 of 9 |
| 2026-11-14 | 154 (137) | 30 | 30 | 10 | 4 of 9 |
| 2026-11-15 | 166 (158) | 32 | 35 | 0 | 6 of 9 |
| 2026-11-19 | 173 (173) | 32 | 39 | 0 | 9 of 9 |

- Tasks in phases 0-8 grew 2.8x before ship. The whole file at HEAD has 185 checkboxes, 178
  ticked (the rest are post-v1 and future scope).
- The plan line read "28 weeks at 4-6 h/week" at the first commit (112-168 h, with Phase 9)
  and reads "24 weeks" now (96-144 h, after Phase 9 was retired, ADR-0097, 2026-11-15).
- Five days of cuts and closing (2026-11-14 to 2026-11-19) took the phases from 4 of 9
  closed to 9 of 9. v1 shipped 4 days after the 2026-11-15 cuts.

## 9. What we would do differently

Nine changes. Each answers a number above.

| # | Change | Evidence it answers | Expected effect |
|---|---|---|---|
| 1 | One PR per work package, with the proof inside it. No separate record or proof PRs. | 150 docs PRs; 66 tickets with a code PR plus a docs proof PR; KAV-171 = 7 PRs | Roughly 1.2 PRs per work package instead of 2-3.7; fewer merges to wait on |
| 2 | Release trains: one staging session and one promotion per wave, not per story. | 101 release PRs for 127 ticketed stories; release p90 41 min | Release PRs drop from about one per story to one per wave |
| 3 | Generated mirrors: ROADMAP, journal, repo guide, dashboard, Confluence and Jira come from one source at wave end. Never hand-edited per story. | ROADMAP in 44% of commits, journal 53%, repo guide 23%; DoD items 4, 8, 9, 10 | Removes most of the 13-15 sync points; docs-only commits fall from 28% |
| 4 | ADRs only for decisions with real alternatives. Labs and learn pages per milestone (course mode), not per story. | 109 ADRs, 113 labs; ADR in 40% and labs in 43% of commits | Fewer, higher-signal records; less time on write-ups |
| 5 | Scope freeze per milestone. Future-scope ideas go to the inbox, no write-ups until v1 ships. | Tasks 61 -> 173; Phase 4 7 -> 32; Phase 8 7 -> 39; Phase 9 retired | Plan hours become predictable; no late cuts |
| 6 | Short sessions per work package plus a resume brief. No multi-day sessions with dozens of compactions. | 755 and 39 compactions in two sessions; 7 sessions over 3 h | Less re-reading and re-deciding after each compaction |
| 7 | Contracts first, then parallel lanes in separate worktrees for independent work (for example Phase 8's 39 tasks). | One agent at a time; 6 accidental overlaps and one collision; 21 h per week from one lane | More than one lane busy at once; fewer collisions because lanes are planned |
| 8 | Batched human gates: one "go" per staging train. Production keeps its own go per change. | 49 "typed go" and 29 "Roshan's go" lines; p90 merge 33-41 min | Fewer interruptions; the human decides per wave, not per story |
| 9 | Measure as you go with an event log (start, gate asked, gate answered, merge). | Gate and wait durations are unknown today; this retro was reconstructed from git and transcripts | The next retro is a query, not archaeology |

## 10. Targets for the Melam pilot

| Metric | Kaval baseline | Melam target |
|---|---|---|
| PRs per work package | median 2 keyed (mean 2.5); KAV-171: 7 | <= 1.2 |
| Sync points per work package | about 13-15 | <= 4 |
| Docs-only commits | 28% | <= 10% |
| Hand edits to generated files | not generated | 0 |
| Baseline changes without an ACR | no baseline | 0 |
| Lanes busy on average | 1 | >= 2 |
| Median merge decision | 3.4 min (last commit -> merge) | <= 2 min |

Baselines come from `pr_anatomy.py`, `commit_mix.py`, `plan_and_dod.py` and
`ci_and_merge.py`. The last four targets need the event log from change 9 to be measurable.

## 11. Caveats

- **Start date.** The repo starts 2026-09-07. Planning started earlier (journal and ADRs from
  2026-08-22; transcripts from 2026-08-19, but only 1.7 active hours before the first
  commit). Calendar totals use the first commit; adding planning adds 16 days.
- **Transcripts.** The main folder alone is incomplete: it shows no activity between
  2026-10-09 and 2026-10-25. The second, worktree-named folder fills that in. Three commit
  days (between 2026-10-17 and 2026-10-24) still have no transcript. Both folders were read
  for timestamps and record types only.
- **Two hour estimates.** Commit-derived 234 h counts non-merge commits at most 2 h apart,
  plus 30 min per burst. Transcript-active 253 h counts every gap of 30 min or less between
  records, which includes time Claude works while Roshan is away and excludes long
  thinking pauses. Neither is a timesheet. Use them as a range, about 230-250 h.
- **Time zone.** 128 bot commits are stored in UTC. All times are converted to UTC+05:30, which
  moves a few commits across week and night boundaries compared with raw author time.
- **Phase headers.** ROADMAP phase headers were closed in bulk at the end (4 of 9 closed on
  2026-11-14, 9 of 9 on 2026-11-19), so header status is not a progress signal.
- **Keyed PRs.** PR-per-ticket counts use the KAV key in the branch name only.
- **Journal signals** are counted lines, not events; they include design text.
- **Not scripted.** The 2026-10-28 collision details and the sync-point list come from Kaval's
  notes and my reading of the Definition of Done, not from a script.

## 12. How to reproduce

Set `KAVAL_REPO` to the Kaval repo path. For sessions, pass both transcript folders. All
scripts are read-only, Python 3.11 standard library only, and pass `ruff check` at line
length 100. `ci_and_merge.py` also needs `gh` logged in.

| Script | Command (from the Melam repo root) |
|---|---|
| `git_timeline.py` | `python docs/retro/commands/git_timeline.py "$KAVAL_REPO"` |
| `commit_mix.py` | `python docs/retro/commands/commit_mix.py "$KAVAL_REPO"` |
| `pr_anatomy.py` | `python docs/retro/commands/pr_anatomy.py "$KAVAL_REPO" KAV-171` |
| `volume.py` | `python docs/retro/commands/volume.py "$KAVAL_REPO"` |
| `plan_and_dod.py` | `python docs/retro/commands/plan_and_dod.py "$KAVAL_REPO"` |
| `scope.py` | `python docs/retro/commands/scope.py "$KAVAL_REPO"` |
| `journal_signals.py` | `python docs/retro/commands/journal_signals.py "$KAVAL_REPO"` |
| `ci_and_merge.py` | `python docs/retro/commands/ci_and_merge.py "$KAVAL_REPO"` |
| `sessions.py` | `python docs/retro/commands/sessions.py "$DIR1" "$DIR2"` (`KAVAL_REPO` optional) |
| all of them | `KAVAL_REPO=... TRANSCRIPT_DIRS="dir1:dir2" bash docs/retro/commands/run-all.sh` |

`common.py` holds the shared helpers. Set `RETRO_TZ_HOURS` to change the time zone (default
5.5) and `SHIP_DATE` to change the ship date (default 2026-11-19). The Jira site is referred
to only as `$JIRA_SITE_URL`; no script reads it.
