# C04: events — low-level design

LLD for ARCH-1.0. Free tier: changes through normal work packages. Built in Stage 2 (WP-13).

## Purpose

Own the append-only log `.melam/events.jsonl` and the state folded from it. It is the only writer
and the only reader of that file. Every other component (C02 ready set, C05 merge order, C07
mirrors, C08 brief, C09 metrics) asks C04 for events or folded state and never opens the file.

## Owns

- Paths: `melam/events/`, tests in `tests/events/`. The data file `.melam/events.jsonl` and its lock `.melam/events.lock` are local and gitignored.
- Provides K3. Uses nothing else.

## Interface

Modules: `model.py`, `log.py`, `fold.py`, `status.py`.

- `Event(ts: str, id: str, event: str, by: str, ref: str, note: str)`: frozen dataclass; field order is the JSON key order.
- `make_event(id: str, event: str, *, by: str = "coordinator", ref: str = "", note: str = "", now: datetime | None = None) -> Event`: stamps `ts` with local time and UTC offset, to the second.
- `validate_event(e: Event) -> list[str]`: reasons it is invalid; empty means valid.
- `append_event(path: Path, e: Event, *, timeout: float = 5.0) -> None`: validates, takes the lock, appends one line.
- `read_events(path: Path) -> ReadResult`: `ReadResult(events: list[Event], skipped: int)`; a missing file gives no events.
- `fold(events: Iterable[Event]) -> dict[str, IdState]`: `IdState(state, since, by, ref, note, pr)`.
- `state_map(folded: Mapping[str, IdState], ids: Iterable[str] = ()) -> dict[str, str]`: plain `id -> state` for C02; ids with no events are `todo`.
- `format_status(folded, ids, skipped, as_json: bool) -> str`.
- `EventError(Exception)`; `LockTimeout(EventError)`.

CLI served (K6, wired by C10): `melam event <id> <event> [--by B] [--ref R] [--note N]` and `melam status [--json]`.

## Behaviour

1. **Validation (on append only).** `ts`: ISO 8601, parseable by `datetime.fromisoformat`, with an offset. `id`: `WP-\d{2,3}`, `G\d+` or `ACR-\d{3}`. `event`: one of the twelve K3 names. `by`: `lane:<name>` (name `[a-z0-9-]+`), `coordinator`, `roshan` or `melam`. `ref`: `#<digits>`, `ACR-<nnn>`, a 7-40 hex sha, or empty. `note`: at most 200 characters, no control characters, and none of `://`, `@`, `.atlassian`, a 12-digit run or a token prefix (`ATATT`, `ghp_`). `gate_passed` only for gate ids, `acr_*` only for ACR ids, every other event only for WP ids.
2. **Append.** Create `.melam/` if missing. Take the lock by `os.open(lock, O_CREAT | O_EXCL | O_WRONLY)`; on failure sleep 50 ms and retry until 5 s, then raise `LockTimeout` (exit 2). Open the log `ab`. If the file is non-empty and its last byte is not LF (a crashed writer), write one LF first so the new line starts clean. Write `json.dumps(obj, ensure_ascii=False)` plus LF as a single `write`, flush, `os.fsync`. Always close and delete the lock in `finally`. Never rewrite or delete a line. The lock is never broken automatically; the error says to delete `.melam/events.lock` only if no `melam` process is running.
3. **Read.** Read bytes, split on LF only, tolerate a trailing CR, ignore blank lines. A line is malformed (skipped, counted) if it is not UTF-8, not a JSON object, lacks a K3 field, or has an unknown `event`. Readers never take the lock and never fail on a bad line.
4. **Fold.** Walk events in file order (append order, not `ts`, because worktrees' clocks can differ). The last event that sets a state wins, per K3: `started`/`unblocked` running; `pr_opened` review; `blocked` blocked; `merged` merged; `done` done; `dropped` dropped; `gate_passed` passed; `acr_opened`/`acr_merged`/`acr_closed` open/approved/rejected. `ready` sets nothing. `IdState.since` is the `ts` of the setting event; `pr` is the latest `#n` ref seen on a `pr_opened` for that id. An id with no events is `todo` (only when the caller passes it in `ids`).
5. **Status output.** Text: one row per id, `ID  STATE  SINCE  REF  NOTE`, sorted by id, then a line `skipped N malformed line(s)` if `N > 0`. JSON: `{"items": [...], "skipped": N, "version": 1}`, sorted keys, 2-space indent. Both are deterministic given the log.
6. **Report lines are not parsed here.** C05 turns a lane's report line into a call to `append_event` (through `melam event`). C09 computes the K3 metrics from `read_events`.

## Errors and fail modes

- Invalid id, event, `by`, `ref`, `note` or timestamp on `melam event`: one plain line, exit 2 (a bad argument). Nothing is written.
- Lock not obtained in 5 s: exit 2 with the lock path and the delete hint. Unwritable `.melam/`: exit 2.
- `melam status` with a missing log prints every known id as `todo`, exit 0. Malformed lines never change the exit code.
- No stack trace and no `.env` read, ever. A crashed writer leaves at worst one partial last line, which readers skip and the next writer fences off with an LF.

## Tests

- `tests/events/test_append.py::test_appends_one_lf_terminated_json_line`
- `tests/events/test_append.py::test_partial_last_line_is_fenced_and_skipped`
- `tests/events/test_append.py::test_lock_timeout_after_five_seconds_exits_2` (shortened timeout in the test)
- `tests/events/test_append.py::test_lock_removed_after_success_and_after_error`
- `tests/events/test_append.py::test_two_processes_append_without_interleaving`
- `tests/events/test_validate.py::test_rejects_url_email_and_long_note`
- `tests/events/test_validate.py::test_event_kind_must_match_id_kind`
- `tests/events/test_read.py::test_skips_malformed_lines_and_counts_them`
- `tests/events/test_fold.py::test_last_state_setting_event_wins_and_ready_is_ignored`
- `tests/events/test_fold.py::test_gate_and_acr_states`
- `tests/events/test_fold.py::test_no_events_is_todo`
- `tests/events/test_status.py::test_json_is_sorted_and_stable`

## Reuse

- No existing code to port. Fold rules are K3's table. Only stdlib: `json`, `os`, `time`, `datetime`, `re`.
- The Windows-safe exclusive lock pattern is `os.open` with `O_EXCL`; do not use `fcntl` or `msvcrt`.

## Open questions

- K3 does not say which id kind each event may use. Rule 1 enforces the obvious pairing; confirm.
- K4 has a `failed` report status and K3 has no matching event (see C05).
