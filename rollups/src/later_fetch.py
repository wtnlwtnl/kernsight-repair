"""Acquire the separate 14--20 Dec check without changing the analysis window."""

from __future__ import annotations

import argparse
from datetime import date
from pathlib import Path

import github_events
import panel
import perf
import rosters
import try_fetch
import verify_commits
from net import Cache, digest
from records import ROOT, Reader, check
from release import Export


def acquire(cache, dest, offline):
    check((ROOT / "archive").resolve() != (dest / "archive").resolve(), "different archive")
    first, last = date(2026, 12, 14), date(2026, 12, 20)
    if not offline:
        github_events.collect(Cache(cache, pause=1.06), first, last)
        rosters.collect(cache)
        client = Cache(cache, pause=1.8)
        perf.collect(client, perf.merge_tasks(cache))
        verify_commits.collect(cache)
        panel.overview(list(panel.audit(cache)))
        perf.collect(client, panel.member_tasks(cache))
    Export(cache, False).write(dest / "archive", actions={})
    reader = Reader(dest / "archive")
    check(
        all(str(first) <= row["merged"][:10] <= str(last) for row in reader.events.values()),
        "unexpected date range",
    )
    check(
        all(reader.variants[n, n]["status"] == "ok" for n in reader.events), "inspect missing rollups"
    )
    flagged = {e.pr for e in reader.cohort() if e.flags()}
    slot = dest / "tries"
    try_fetch.acquire(cache, slot, offline, reader=reader, valid=flagged)
    (slot / "SHA256SUMS").write_text(
        "".join(f"{digest(x.read_bytes())}  {x.name}\n" for x in sorted(slot.glob("*.csv")))
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("cache", type=Path, help="empty or resumed private cache specific to this week")
    p.add_argument("--output", type=Path, default=ROOT / "later")
    p.add_argument("--offline", action="store_true")
    a = p.parse_args()
    acquire(a.cache, a.output, a.offline)
