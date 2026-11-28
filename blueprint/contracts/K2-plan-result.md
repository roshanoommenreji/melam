# K2: plan result

> Contract. Frozen: `blueprint/BASELINE.lock` lists it, so it changes only through an ACR. The
> version and its approval come from `python -m melam.guard status`.

This is the output of `melam plan --json` (C02). The renderers (C03), lanes (C05) and the control
tower read it.

```json
{
  "version": 1,
  "waves": [
    {"index": 1, "items": ["WP-00", "WP-01"]},
    {"index": 2, "items": ["WP-02"]}
  ],
  "critical_path": ["WP-01", "WP-02", "WP-03", "WP-06", "WP-07", "G1"],
  "width": 4,
  "conflicts": [
    {"wave": 3, "a": "WP-03", "b": "WP-04", "path": "blueprint/components/"}
  ],
  "ready": ["WP-10"],
  "eta": {
    "lanes_max": 4,
    "hours_per_size": {"S": 1, "M": 3, "L": 6},
    "wave_hours": [3, 3],
    "total_hours": 6
  }
}
```

## Rules

1. **Waves are Kahn layers over `needs`.** Every WP and gate is placed in exactly one wave: one more
   than the highest wave among its needs. A contract id in `needs` is satisfied by the contract's
   file existing, so it adds no layer. Wave `index` starts at 1. Items are sorted by id.
2. **Critical path** is the longest chain by weight (S = 1, M = 2, L = 3, gate = 0). Ties go to the
   lower id. It is listed from start to end.
3. **`width`** is the largest number of WPs (gates excluded) in one wave.
4. **`conflicts`** lists every pair of WPs in the same wave whose `owns` overlap (K1 rule 4), with
   the shorter of the two prefixes as `path`. An empty list is the expected state.
5. **`ready`** lists the items in state `todo` (no events yet) whose needs are all done. A WP is
   done when its K3 state is `merged`, or `done`; the coordinator records `done` only after the
   WP's PR merged, or for Inception WPs that ride in one PR. A gate is done when `passed`. A
   `dropped` need does not count as done: its dependants wait for replanning. With no event log,
   `ready` is wave 1.
6. **`eta`** uses `hours_per_size` (the default above, until at least three WPs of a size have K3
   data; then the median `started` → `pr_opened` hours for that size). A wave takes the sum of its
   WPs' hours divided by `min(lanes_max, number of WPs)`, rounded up to whole hours; gates add
   nothing. The total is the sum over waves.
7. The output is deterministic: the same inputs always give byte-identical JSON (sorted keys,
   2-space indent).
