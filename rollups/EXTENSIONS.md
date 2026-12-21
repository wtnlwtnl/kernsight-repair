# Additional analyses and when they were chosen

2026-12-21 UTC. Read [PROTOCOL.md](PROTOCOL.md), [DESIGN.md](DESIGN.md)
and [case/PLAN.md](case/PLAN.md) first. The original endpoint and date
window remain fixed. These checks are exploratory. A private progress
calculation had 23 complete events (9 positive gains), no gain among
15 events restricted to primary benchmarks, frequent small effects, and
a visible benefit to testing more members. The full sample was still
downloading. The list of candidate probes had 74 tests-only PRs. Local
profiling of the first linked case had begun. We have not used the checks
below to select the cohort. Reporting a result here does not make it an
independent test.

## Dependence, thresholds and evidence strength

1. Identify probes whose PR snapshot changes only paths below `tests/`,
   with matching PR and unrolled diff statistics. A largely inert change
   to compiler behavior is plausible for such a probe. Version strings,
   build environment, layout and measurement noise can still differ.
   Count their positive matches in the original panel. Remove these rows,
   and then re-anchor all remaining rows and the bundle to the first
   such probe in roster order. Hold the service's bundle threshold fixed
   in the re-anchoring and recompute the magnitude rule. Include events
   that lose every flag in the accounting. This is a diagnostic for
   shared baseline effects, without assuming a pure placebo.
2. Report how much of the result survives when a cell needs one matching
   compiler or library change, or when gains are weighted by the positive
   fractional change. Also measure how many gain events survive removing
   any one affected benchmark name. Retain the original event weights.
3. On the complete x86 instruction panels, seek the same public comparisons
   for the cycles counter. Check common support and same-sign flags. Hold
   the original instrument fixed when selecting the panels. This second
   measurement shares executions and can have different variability. Do
   not count it as another sample. Inspect tool support before analysis.

## Coverage when measurements are missing

Bound loss from stopping at the first result in a fixed order and after
continuation, over the same unrestricted binary completions as in the
main analysis. Enumerate feasible first hits, then minimize or maximize
the union of remaining hits outside the observed prefix. Also bound the
coverage difference between two fixed query prefixes on each cell. Test
both calculations by enumerating all completions of small tables.
Marginal bounds on two different rules cannot be subtracted as if their
extremes occurred in the same completion.

## Reporting

Report both the all-merge conditional range and the range on merges with
evidence where appropriate. Inspect week-level clustering and leave out
the previously seen merges. Show failures, conflicting observations,
counters and provenance alongside successes. Keep project narratives
and local case outcomes outside the sampling denominator.
