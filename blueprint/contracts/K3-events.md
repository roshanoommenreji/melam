# K3: events (`.melam/events.jsonl`)

> Contract. Frozen: `blueprint/BASELINE.lock` lists it, so it changes only through an ACR. The
> version and its approval come from `python -m melam.guard status`.

The file is append-only: one JSON object per line, UTF-8, LF. It is local state and gitignored.
It is the source of every WP's status, every metric and the resume brief.

```json
{"ts": "2026-11-23T14:05:00+05:30", "id": "WP-07", "event": "pr_opened", "by": "lane:wp-07", "ref": "#12", "note": "14 tests"}
```

| Field | Rule |
|---|---|
| `ts` | ISO 8601 with UTC offset |
| `id` | A WP, gate or ACR id (`WP-07`, `G1`, `ACR-003`) |
| `event` | `ready`, `started`, `pr_opened`, `blocked`, `unblocked`, `merged`, `done`, `dropped`, `gate_passed`, `acr_opened`, `acr_merged` or `acr_closed` |
| `by` | `lane:<name>`, `coordinator`, `roshan` or `melam` |
| `ref` | `#<pr>`, `ACR-<nnn>`, a commit short sha, or `""` |
| `note` | At most 200 characters. No URLs, hostnames, emails or secrets |

## Fold rules (state per id = the last event that sets a state)

| Event | State |
|---|---|
| `started`, `unblocked` | `running` |
| `pr_opened` | `review` |
| `blocked` | `blocked` |
| `merged` | `merged` |
| `done` | `done` |
| `dropped` | `dropped` |
| `gate_passed` | `passed` (gates) |
| `acr_opened` / `acr_merged` / `acr_closed` | `open` / `approved` / `rejected` (ACRs) |

- `ready` is informational and sets no state.
- An id with no events is `todo`.

## Writing and reading

- **Writers append whole lines only**, under a lock file `.melam/events.lock`. Create it
  exclusively, retry every 50 ms for up to 5 s, then give up with exit code 2. They never rewrite
  or delete a line.
- **Readers skip malformed lines** and report how many they skipped. They never fail on one.
- **Lanes do not write the file directly.** They report a line (K4) and the coordinator appends
  the event. In Stage 2 this is `melam event`.

## Metrics derivable (used by C09)

| Metric | Measured from |
|---|---|
| Lead time | first `started` → `merged` |
| Review wait | `pr_opened` → `merged` |
| Blocked time | the sum of `blocked` → `unblocked` |
| PRs per WP | the count of `pr_opened` |
| Lanes busy | overlapping `started` … `pr_opened` intervals |
| Merge decision time | gaps between consecutive `merged` events by `roshan` that are at most 15 min apart (one sitting); its median is the pilot metric |
