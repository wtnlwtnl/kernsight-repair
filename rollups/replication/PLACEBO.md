# A same-binary check for accidental agreement

21 December 2026 UTC, after local observations of the first 15
rollups on both versions of the runner, before the unflagged comparator
run. We know that some triplets vary visibly and others hardly at all.
This check uses the three repeated processes that were already in the
design. It does not provide fresh independent measurements, an estimate
of the production service's false alarm rate or the operating point
of its bot.

## Question

Can a pair of local increases happen when the three roles use exactly
the same compiler? How important is sharing the reference? A small
parent value can make two apparent increases occur together.

## Same-binary diagnostic

Use all the P, W, A and B triples from the 31 selected tasks. Report
the controlled environment and original wrapper separately. Report
the additional C control separately on the 30 tasks with a match.
Never combine original and controlled runs within a triple. Verify
commands and program identities with the main scorer.

For each fixed triple of repeated counts, examine every assignment
of one run as the parent and the other two as the two comparison runs.
Use strict positive direction, then increases of at least 0.1%, 0.2%
and 0.5% relative to the assigned parent. Report across triples the
fraction with any admissible parent making **both** comparisons rise
and the mean fraction of assignments doing so. Also show how many
of the six directed individual pairs clear the threshold on average.
Report separately the actual ordering in which the first process is
treated as the parent. Do not assume the assignments are exchangeable.
For the direction-only check, whenever a triple has a unique minimum,
one third of its assignments give two increases. This is an arithmetic
property, independent of the size of any difference.

## Local signal on the same scale

As a descriptive reference, use the 27 single-run combinations formed
by taking one value each from P, W and B (and separately P, W and C).
For each draw use the same P for both comparisons. Average over the
27 combinations per rollup, then over rollups. Report the actual
first runs alongside these finite averages. Compare with requiring
both rises on the three medians, and again with full range separation.
Only the latter two summaries use more than one value per version
for a decision. Count the number of rollups, not combinations, as the
amount of information. Keep failures and partial triples visible.

These calculations concern local measurement variability and the
mechanical consequences of the common parent. A different release
version or different binary layout can introduce variation outside
this same-file check. The CI sample is selected on earlier service
responses, with one low-cost task per originally positive event.
It cannot estimate the share of the 31 historical cases due to noise.
### Using independent choices of a parent run

Addendum before the first calculation. Also compare the 27 P, W and
member choices with all 81 combinations that choose the parent run
for W and the parent run for the member independently, with replacement.
This preserves each marginal comparison. The number meeting both
thresholds cannot decrease by sharing a parent, as a *fraction* of
the choices. The two pass fractions conditional on P are both
nonincreasing in P, so their empirical covariance is nonnegative.
Compute the mean and maximum excess from sharing, and count the
rollups for which it is nonzero. This asks only how the arithmetic
behaves on those measured values. It is not an estimate of how
independent infrastructure would perform.
