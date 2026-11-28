"""Session shape from Claude Code transcripts: spans, active hours, compactions, overlaps.

Usage: python sessions.py DIR [DIR ...]      (or TRANSCRIPT_DIRS=dir1<pathsep>dir2)
       KAVAL_REPO=<repo> adds a commit-day versus transcript-day coverage check.
Reads ONLY the "timestamp", "type" and "subtype" fields of each JSONL record. No message
content is printed or stored. Compactions = records with type "system" and subtype
"compact_boundary". Active hours = sum of gaps between consecutive records that are <= 30 min.
"""

from __future__ import annotations

import glob
import json
import os
import sys
from datetime import datetime, timedelta

from common import TZ, git

GAP = timedelta(minutes=30)


def read_session(path: str) -> tuple[list[datetime], list[datetime]]:
    stamps: list[datetime] = []
    compactions: list[datetime] = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            rec = json.loads(line)
            ts = rec.get("timestamp")
            if isinstance(ts, str):
                when = datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone(TZ)
                stamps.append(when)
                if rec.get("type") == "system" and rec.get("subtype") == "compact_boundary":
                    compactions.append(when)
    stamps.sort()
    return stamps, compactions


def segments(stamps: list[datetime]) -> list[tuple[datetime, datetime]]:
    out = []
    start = prev = stamps[0]
    for t in stamps[1:]:
        if t - prev > GAP:
            out.append((start, prev))
            start = t
        prev = t
    out.append((start, prev))
    return out


def hours(segs: list[tuple[datetime, datetime]]) -> float:
    return sum((b - a).total_seconds() for a, b in segs) / 3600


def overlaps(all_segs: list[list[tuple[datetime, datetime]]]) -> list[tuple[int, int, str, float]]:
    found = []
    for i, a in enumerate(all_segs):
        for j in range(i + 1, len(all_segs)):
            minutes = 0.0
            first = None
            for s1, e1 in a:
                for s2, e2 in all_segs[j]:
                    lo, hi = max(s1, s2), min(e1, e2)
                    if hi > lo:
                        minutes += (hi - lo).total_seconds() / 60
                        first = first or lo
            if minutes >= 10 and first:
                found.append((i + 1, j + 1, str(first.date()), minutes))
    return found


def main() -> None:
    dirs = sys.argv[1:] or [d for d in os.environ.get("TRANSCRIPT_DIRS", "").split(os.pathsep) if d]
    if not dirs:
        sys.exit("usage: sessions.py DIR [DIR ...]")
    files = sorted(f for d in dirs for f in glob.glob(os.path.join(d, "*.jsonl")))
    data = []
    for f in files:
        stamps, comp = read_session(f)
        if stamps:
            data.append((stamps[0], f, stamps, comp))
    data.sort(key=lambda r: r[0])
    all_segs = []
    print("id | MB | first | last | span h | active h | breaks>30m | compactions")
    for n, (first, f, stamps, comp) in enumerate(data, 1):
        segs = segments(stamps)
        all_segs.append(segs)
        span = (stamps[-1] - first).total_seconds() / 3600
        print(f"S{n} | {os.path.getsize(f) / 1e6:.1f} | {first:%Y-%m-%d %H:%M} | "
              f"{stamps[-1]:%Y-%m-%d %H:%M} | {span:.1f} | {hours(segs):.1f} | "
              f"{len(segs) - 1} | {len(comp)}")
    spans = [(r[2][-1] - r[0]).total_seconds() / 3600 for r in data]
    multi_day = sum(1 for r in data if r[0].date() != r[2][-1].date())
    print(f"files={len(data)} size_MB={sum(os.path.getsize(r[1]) for r in data) / 1e6:.0f}")
    print(f"spans > 3 h: {sum(1 for s in spans if s > 3)}; crossing a calendar day: {multi_day}")
    cts = sorted(t for r in data for t in r[3])
    by_month: dict[str, int] = {}
    for t in cts:
        by_month[f"{t:%Y-%m}"] = by_month.get(f"{t:%Y-%m}", 0) + 1
    print(f"total compactions={len(cts)}; by month: {by_month}")
    merged = sorted(t for r in data for t in r[2])
    union = segments(merged)
    print(f"union active hours (gap<=30m, overlaps counted once)={hours(union):.1f}; "
          f"first={merged[0]:%Y-%m-%d} last={merged[-1]:%Y-%m-%d}")
    for i, j, day, minutes in overlaps(all_segs):
        print(f"overlap S{i}/S{j}: {minutes:.0f} min, first on {day}")
    repo = os.environ.get("KAVAL_REPO")
    if repo:
        t0 = datetime.fromisoformat(git(repo, "log", "--reverse", "--format=%aI").split()[0])
        pre = [(a, min(b, t0)) for a, b in union if a < t0]
        print(f"transcript-active hours before the first commit ({t0:%Y-%m-%d})={hours(pre):.1f}")
        cdays = {datetime.fromisoformat(s).astimezone(TZ).date()
                 for s in git(repo, "log", "--no-merges", "--format=%aI").split()}
        tdays = {t.date() for t in merged}
        missing = sorted(d for d in cdays if d not in tdays)
        print(f"commit days (non-merge)={len(cdays)}; with transcript activity="
              f"{len(cdays & tdays)}; without={len(missing)}")
        if missing:
            print(f"days without transcript: {missing[0]} .. {missing[-1]} ({len(missing)} days)")


if __name__ == "__main__":
    main()
