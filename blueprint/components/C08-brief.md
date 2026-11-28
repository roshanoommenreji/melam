# C08: brief — low-level design

> LLD for ARCH-1.0. Free tier: changes through normal work packages. Built in Stage 2 (WP-15).

## Purpose

A new session should not need the story re-told. C08 writes a resume brief of 30 lines or fewer, from the folded events and git: what is done, what is running, what waits on Roshan, what can start next, and what is blocked. It replaces re-explaining and keeps sessions short.

## Owns and contracts

- Owns `melam/brief/` (architecture.toml). Tests in `tests/brief/`, granted by the WP's `owns`.
- Uses K3 (the fold), K5 (`melam.toml`: project name, `merge.mode`, `lanes.max`). Provides no contract.
- Also needs the ready set. architecture.toml lists only K3 and K5 as C08's contracts, but "next ready WPs" needs K1 and K2. C08 calls the C02 plan function and does not recompute (see Open questions).
- Writes `.melam/brief.md` (gitignored). Never writes anything else.

## Interface

Modules under `melam/brief/`:

- `facts.py`: `gather(root: Path, since: datetime | None) -> Facts`. It reads the K3 fold and runs `git log`.
- `render.py`: `render_brief(facts: Facts, max_lines: int = 30) -> str`
- `build.py`: `write_brief(root: Path) -> Path` (builds, writes `.melam/brief.md`, returns the path)
- `build.py`: `run(args: argparse.Namespace) -> int` serves `melam brief` (no `--wp`).

`Facts` holds plain lists: `done`, `running`, `waiting`, `next_ready`, `blocked` (each entry is a short string with the id), plus `branch`, `dirty_files`, `skipped_event_lines` and `since`.

CLI (K6): `melam brief [--wp ID]`. Without `--wp`, C08 prints the brief and refreshes `.melam/brief.md`. With `--wp ID`, C10 hands the call to C05, which writes that lane's brief (K4). C08 never writes lane briefs.

## Behaviour

1. **Find "last brief".** Read the first line of the old `.melam/brief.md`, `<!-- generated 2026-11-23T14:05:00+05:30 -->`. If the file is missing, `since` is `None` and "done" lists the last 5 merged WPs.
2. **Fold** `.melam/events.jsonl` with the C04 reader (malformed lines are skipped and counted). With no events file, the brief says "no events yet" and shows only the next ready WPs.
3. **Done since last brief:** ids whose latest `merged` or `done` event is newer than `since`, with the PR ref. Plus `git log --since=<since> --no-merges --format=%h %s` capped at 5 subjects.
4. **Running lanes:** state `running`, with the lane name from the `by` field of the last `started` event and the time since it started.
5. **Waiting on Roshan** (the part that matters most), in this order:
   - PRs to merge: ids in state `review`, with the ref, oldest first. The order is the merge order of the card (dependency, then lower risk, then smaller).
   - ACRs in state `open`, marked as red.
   - Gates whose needs are all done and which are not `passed`.
6. **Next ready WPs:** from the C02 `ready` list, minus anything running or in review. It is shown up to `lanes.max` minus the number of running lanes, so the brief says how many lanes are free.
7. **Blockers:** ids in state `blocked`, with the `note` of the last `blocked` event (200 characters at most).
8. **Footer:** current branch, the number of uncommitted files (`git status --porcelain`), and the number of skipped event lines if above 0.
9. **Fit in 30 lines.** The header takes 2 lines, and each section is a heading plus items. Each section may use at most 6 item lines; the rest collapse to `+N more (melam status)`. An empty section shows `none` on its heading line. The output is sorted and uses no clock except the header time, so the same state gives the same brief.
10. **Session start.** In Stage 2 the coordinator runs `melam brief` first. In Stage 3 the plugin's SessionStart hook runs it (C10).
11. **No network.** C08 never calls GitHub or Atlassian. If git is missing, the git parts are left out and one footer line says so.

Example (abridged):

```
<!-- generated 2026-11-23T14:05:00+05:30 -->
# Melam resume brief — branch wp/WP-12-sync, 2 uncommitted files
Done since last brief: WP-05 #4, WP-06 #5
Running (2 of 4 lanes): WP-12 lane:wp-12 1h10m, WP-13 lane:wp-13 25m
Waiting on Roshan: merge WP-11 #9; ACR-001 open; gate G2
Next ready: WP-15, WP-16 (2 lanes free)
Blocked: none
```

## Errors and fail modes

- Exit 0 whenever a brief was written, including with no events and with git missing (a degraded brief is still useful).
- Exit 1 if `.melam/` cannot be written ("cannot write .melam/brief.md: <reason>").
- Exit 2 if no `melam.toml` is found above the working directory.
- A brief never fails because of a bad event line.

## Tests

- `tests/brief/test_render.py::test_brief_never_exceeds_30_lines`
- `tests/brief/test_render.py::test_overflow_collapses_to_plus_n_more`
- `tests/brief/test_render.py::test_same_state_gives_identical_brief`
- `tests/brief/test_facts.py::test_done_since_uses_timestamp_in_brief_header`
- `tests/brief/test_facts.py::test_waiting_lists_review_acr_and_ready_gates`
- `tests/brief/test_facts.py::test_next_ready_excludes_running_and_respects_free_lanes`
- `tests/brief/test_facts.py::test_blocked_shows_last_note`
- `tests/brief/test_build.py::test_no_events_file_still_writes_brief`
- `tests/brief/test_build.py::test_malformed_event_lines_are_counted_not_fatal`
- `tests/brief/test_build.py::test_missing_git_degrades_with_one_footer_line`

## Reuse

- The idea of reading the last activity per project, as `sessionDates` does, from `Desktop\Claude\vault\.dashboard\scan-projects.mjs` (it is Node; port only the idea, not the code).
- The C04 fold and the C02 `ready` function. Nothing else to port.

## Open questions

- architecture.toml says C08 uses K3 and K5 only, but the ready list needs K1 and K2. Add `K1` and `K2` to C08's `uses` by ACR, or leave the ready list to a call into C02 and accept the gap?
- Should the brief also list open PRs that no event mentions (a lane that forgot to report)? It would need `gh`; left out for now.
