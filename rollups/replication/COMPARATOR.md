# Does an unflagged change also pass the local check?

21 December 2026 UTC. Exploratory extension to the [transport
test](PLAN.md), after inspection of early outcomes. In one partial check
eight of the first ten events with all original-setting observations
satisfied all three strict directional comparisons. We have seen the
archived multi-member table and its results. We have not selected or run
the additional comparator versions below. This extension does not change
the 31 tasks, their order, thresholds, four selected versions or primary
outcomes.

## Motivation

A is the member with the largest coverage across the rollup. It can be
unusually cheap on the particular task chosen for B, the additional
match. Even a member that did not match this task in the archive could
exceed A and the parent locally. Requiring a higher count in the rollup
does little to differentiate the two members since that comparison is
shared. An additional within-task comparison can probe this explanation.

## Selection before measuring

For each of the same 31 events, keep the exact selected configuration,
P (parent), W (whole), A (best) and B (additional match). Exclude A and
B. Admit a member as a candidate C only if it has **no service relevance
flag in either direction** on this configuration in the original
instruction archive. Prefer the same source path tier as B. Among the
remaining ties prefer the smallest absolute difference in changed lines
(additions plus deletions) from B, then the earliest roster position.
Use the original PR metadata, as in the replay. Do not use the sign or
size of the unflagged change, local outcomes, other benchmarks or later
discussions to pick C. Retain an ineligible event with a reason if no
such member exists. Count availability, tier matches and diffstat
agreements. Keep every failed or missing observation visible.

## Protocol and comparisons

Measure each C last, in a separate pass after the four original versions,
on the same host, path and input using the same runner. Use three fresh
processes and both [version settings](DETERMINISM.md) for each. The
position is fixed. A time or order effect could confound the comparison.
The outcomes are instruction references, with no throughput claim.

* Use the same nested checks and margins (strictly positive, then at least
  0.1%, 0.2%, 0.5%) for C in place of B. On the common sample report
  counts for B only, C only, both and neither on the three-way condition.
* Compare B directly to C on the selected task. Report strict and
  margin-qualified increases, then also require all three original
  inequalities for B. Analyze the original archive, local medians and
  strict separation of local triplicates. A positive margin uses the
  count on the right side as denominator. For separation, compare the
  minimum on the left to the maximum on the right. Use both settings
  and show counts for same-tier comparisons separately.
* Treat one event as one observation. These versions need not be
  exchangeable, and absence of a service flag cannot establish a true
  negative. Do not label the resulting fractions as sensitivity or
  specificity. The question is whether the direction alone would
  distinguish the archived additional match from an apparently
  unremarkable alternative.
