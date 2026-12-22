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

## Results

The [specification](https://github.com/wtnlwtnl/kernsight-repair/commit/997af68)
fixed the join and margins for this additional analysis. Run
`python -S src/alignment.py` from `rollups/` after generating the
[repetition and comparator tables](README.md). It uses the verified
task values, the service archive and the second counter release.

| Passing three comparisons at 0.2% | Controlled local pass | Controlled local fail | Total |
|---|---:|---:|---:|
| Archive pass | 11 | 6 | 17 |
| Archive fail | 3 | 11 | 14 |
| Total | 14 | 17 | 31 |

Medians give **11** joint successes. Requiring all local repeat pairs
leaves ten, across nine benchmark names. All ten pass in the local
setting without the version controls as well, even using repeat
ranges. All have the additional unflagged comparator C, and B
exceeds C by the same margin across the controlled runs.

Within these ten, seven also pass all three comparisons numerically on
AArch64. Two do so for CPU cycles on x86-64, #162631 and #165760. On
AArch64 six of the ten reproduce the service matching pattern, which
requires upward flags on W and B but no upward flag on A. None of the
ten do so on cycles. The numerical rule does not use the service noise
threshold. The two checks start from the **same ten** and use different
counters. Marginal counts for one rule cannot be read as subsets of
another.

For #162117 a full AArch64 four-way comparison is unavailable. For
#164285 there is no C. These are two different omissions. A single
indicator appearing in several rows does not provide several observations.

* [aligned.csv](results/aligned.csv) shows the individual comparisons
  on the fixed inputs. `archive`, `controlled`, `original`, `arm` and
  `cycles` each require all three contrasts. The `_bp` columns give
  their minimum signed margin in basis points. `bc` uses only B against
  C with version controls. `repeat` requires both `archive` and
  `controlled`. The `_flag` columns test the service pattern on the
  stated counter independently of numerical cutoffs. A blank cell means
  the test could not be performed.
* [intersections.csv](results/intersections.csv) reports the shared
  denominator separately for each pair of rules. `p10` counts the first
  rule only, `p01` the second only, `p00` neither and `p11` both.
  `intersection` lists the rollups in `p11`.
* In the lower panel of the article figure, each column is one rollup.
  Groups sort by the archive and controlled median outcomes. Within each
  group the sort uses controlled range, Arm then cycle outcome, pass first
  and missing last, then ascending rollup number.
