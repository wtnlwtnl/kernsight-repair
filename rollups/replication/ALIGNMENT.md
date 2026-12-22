# Does the very same contrast survive?

22 December 2026 UTC. This is an exploratory analysis **after** seeing the
[original replication](README.md), including the per-case plot, comparator
results, cross-architecture, margin and cycle analyses. We have seen
individual examples. No new run or held-out observations are involved.
The aim is to avoid a misleading reading of marginal totals. Fourteen
successes on one machine and seventeen on another need not be fourteen
repeated successes. Nor do the earlier panel-wide robustness checks
require the member and configuration chosen for this exercise.

## Fix all choices before intersecting

Take the original [31 selections](cases.csv), with one vote per rollup.
Keep the four versions (parent P, rollup W, best single A and an additional
match B) and the same benchmark, profile, scenario, backend and front-end
thread count. No replacement with a cheaper key, a different member or a
more convincing example after changing the measurement. For AArch64
change only the target. Require all four values on each counter. AArch64
need not have a service flag to be eligible. Count unavailable cases
separately. Verify that the revisions, parent and counts align.

Use exactly the three tests in the [selection plan](PLAN.md) together,
namely B over A, B over P and W over P. Work on integer counts. Use
strict direction, then inclusive 0.1%, **0.2%** and 0.5% on each contrast,
relative to its own denominator. The local range rule compares the least
favorable repeat pair on each contrast. Keep a change in direction
separate from missing observations.

* Primary comparison for this check. Pair the service x86-64 instruction
  counts and controlled new medians, then controlled ranges. Give all
  four cells on the shared rollups and the number of distinct benchmark
  names in the intersection. Show the original runner setting too.
* Additional checks. Pair the intersection of archive and controlled
  new runs with the service's AArch64 instructions and separately
  with its x86-64 CPU cycles on that exact configuration. Also check
  whether the very same B and W (and not A) have service increases on
  each counter. Keep that label distinct from the numerical test.
  For the subset with an unflagged C, add B over C in the controlled
  local runs to the first intersection. Do not substitute the service
  flag for this gap.
* Save one row per rollup, margin and local summary statistic. Preserve
  both minimum signed margins and binary decisions. Check all scores
  that have been computed previously against the separate analyses.

The service reports counts on different hardware with a different
protocol. CPU cycles are neither elapsed time nor instructions.
Intersection counts are descriptive and depend on the original selection.
The three comparisons say nothing about the gains from other choices of
members or workloads in the same rollup.
