# Could a better choice of additive weights have been enough?

21 December 2026 UTC. Exploratory analysis, before collecting source
outcomes for the three four-PR rollups. For #165760 the outcomes of the
24-state menu and part of the parent additions are already known,
including the main cost and feasibility patterns. This follow-up was
motivated by the question of whether errors in the projections of
[DECISIONS.md](../DECISIONS.md) reflect a weak choice of weights.

Consider one program and output mode at a time. Use the 16 states with
each of A, B, C and D present or absent. In #165760 omit R, hold the
other 20 members fixed and report the five targeted workloads in each
of object and link mode separately, retaining their overlap. In each of
the three four-member experiments use the full menu of inputs, including
the four gains where measured. Keep the sets and the choice of counts
consistent with the [decision check](../src/decision_audit.py). No new
measurement is required.

## Two separate tests

1. How closely could *any* affine function of the four presence bits
   reproduce all 16 counts for this input? Find the smallest possible
   maximum absolute residual. Repeat allowing every observed count to
   move independently anywhere in its three-run range, and then enlarge
   ranges by both W builds when available for the same input and mode.
   Normalize the residual by the named parent's median in basis points.
   Report counts above 0, 1, 10 and 20 basis points and the maximum.
   These lower bounds give an additive oracle all 16 outcomes. They
   assess the descriptive model on a finite menu. Use the separate
   held-out analysis for predictive errors.
2. Could any affine score with any intercept reproduce the pass and fail
   decisions of this single input? Use the same four fixed caps, focusing
   on 0.2%, plus the transferred ratio where available. For gain inputs
   use W as reference. First use the median verdict. Then demand a
   counterexample using only the states whose labels cannot change over
   the run ranges, including the enlarged W range. Ignore ambiguous
   labels. Permit a different affine score for every input and threshold.
   A contradiction even with that freedom is strong evidence against
   the additive explanation of that particular decision. If none exists,
   report that too. Classification can succeed despite cost residuals.

## Checks that can be read without a fitted model

Assign signed integer weights to a few of the 16 versions so the two
sides have equal total weight and equal weighted numbers of each PR.
Every additive model must give equal weighted predictions. If even the
closest weighted observations differ by `d` and the sum of absolute
weights is `s`, some absolute error is at least `d/s`. For classification,
it is impossible for the two sides to consist entirely of passes and
entirely of failures. Print the states, weights, counts and any such
witnesses. Enumerate minimally dependent sets of at most six rows of
the four-bit design augmented by a constant. Check both questions
against independently formulated linear programs on the released data
and on edge cases.

Summarize by input within a study. A resampling interval or a population
hypothesis test would be inappropriate here. The output modes share
three workloads and the same source states. Failure to fit the measured
data could result from rebuild or layout variation. Three same-binary
measurements cannot bound all variation between rebuilds. A residual
does not identify an interaction in the code or the correct repair. A
single-input contradiction does not imply that predicting a jointly
feasible or minimal set must fail. All of these analyses use measured
outcomes and supply no new prospective search algorithm.
