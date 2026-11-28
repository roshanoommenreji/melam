"""Commit timeline: totals, span, gaps, ISO weeks, effort bursts, night and weekend share.

Usage: python git_timeline.py "$KAVAL_REPO"
Effort estimate: non-merge commits <= 2 h apart form a burst; burst length is last minus
first plus 30 min. A burst that crosses midnight is split at midnight. Merge commits are
excluded because GitHub creates them at merge time, not while work happens.
"""

from __future__ import annotations

import os
from collections import Counter, defaultdict
from datetime import datetime, timedelta

from common import TZ, commit_times, git, repo_arg

BURST_GAP = timedelta(hours=2)
PAD = timedelta(minutes=30)
GAP_DAYS = 4


def bursts(times: list[datetime]) -> list[tuple[datetime, datetime]]:
    out: list[tuple[datetime, datetime]] = []
    start = prev = times[0]
    for t in times[1:]:
        if t - prev > BURST_GAP:
            out.append((start, prev))
            start = t
        prev = t
    out.append((start, prev))
    return out


def per_day_hours(spans: list[tuple[datetime, datetime]]) -> dict[str, float]:
    hours: dict[str, float] = defaultdict(float)
    for a, b in spans:
        b = b + PAD
        while a.date() != b.date():
            midnight = datetime.combine(a.date() + timedelta(days=1), datetime.min.time(), TZ)
            hours[str(a.date())] += (midnight - a).total_seconds() / 3600
            a = midnight
        hours[str(a.date())] += (b - a).total_seconds() / 3600
    return hours


def main() -> None:
    repo = repo_arg()
    allc = commit_times(repo)
    merges = commit_times(repo, True)
    days = sorted({t.date() for t in allc})
    span = (days[-1] - days[0]).days + 1
    jr = sorted(f for f in git(repo, "ls-files", "docs/journal").split() if f.endswith(".md"))
    pre = datetime.fromisoformat(jr[0].rsplit("/", 1)[-1][:-3]).date()
    print(f"earliest journal/ADR date={pre}; days before first commit={(days[0] - pre).days}")
    print(f"timezone offset used: {TZ.utcoffset(None)}")
    print(f"commits total={len(allc)} merges={len(merges)} non_merge={len(allc) - len(merges)}")
    print(f"first={days[0]} last={days[-1]} span_days={span} active_days={len(days)}")
    print(f"gaps >= {GAP_DAYS} days between commit days:")
    for a, b in zip(days, days[1:], strict=False):
        if (b - a).days >= GAP_DAYS:
            print(f"  {a} -> {b} ({(b - a).days} days)")
    weeks = Counter(f"{t.isocalendar().year}-W{t.isocalendar().week:02d}" for t in allc)
    print("commits per ISO week:", " ".join(f"{k[-3:]}={v}" for k, v in sorted(weeks.items())))
    nm = commit_times(repo, False)
    spans = bursts(nm)
    day_h = per_day_hours(spans)
    total = sum(day_h.values())
    peak_day, peak = max(day_h.items(), key=lambda kv: kv[1])
    per_week = total / (span / 7)
    print(f"bursts={len(spans)} effort_hours={total:.0f} hours_per_calendar_week={per_week:.1f}")
    print(f"avg_hours_per_active_day={total / len(day_h):.1f} peak={peak:.1f}h on {peak_day}")
    print(f"days_ge_8h={sum(1 for h in day_h.values() if h >= 8)}")
    ship = datetime.fromisoformat(os.environ.get("SHIP_DATE", "2026-11-19") + "T23:59:59").replace(
        tzinfo=TZ
    )
    before = [h for d, h in day_h.items() if d <= str(ship.date())]
    ship_days = (ship.date() - days[0]).days + 1
    print(f"through ship date {ship.date()}: {ship_days} days, effort_hours={sum(before):.0f}, "
          f"{ship_days / 7:.1f} calendar weeks, {sum(before) / (ship_days / 7):.1f} h/week")
    night = sum(1 for t in nm if t.hour >= 22 or t.hour < 6)
    weekend = sum(1 for t in nm if t.weekday() >= 5)
    print(f"non-merge commits 22:00-06:00={night}; on Sat/Sun={weekend} of {len(nm)}")


if __name__ == "__main__":
    main()
