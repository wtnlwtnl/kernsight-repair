# What does the last affordable request buy?

## Follow-up specified after inspecting nominal designs

In [the fixed-size study](remaining.md), choosing the better
of the union and width-independent cutoffs, using only design
constants, matched every optimized cutoff. This matters to
implementation. If two simpler methods always suffice, there
is little reason to optimize over the crossing position.

A two-edit proposal among three candidates uses 21 pilot calls
and four further calls per request. Under the stated cap of 80
calls it can afford **14** matched requests. The original trial
used 13, which maximizes binomial power at 80% for its original
target. These are different targets. For the finite roster the
remaining queue size also changes with the design.

We know the results at the original sizes, have inspected the
arithmetic of the new cutoffs and calculated the illustrative
binomial powers. In particular N = 33, n = 14 and B = 3 or 4
gives k = 12 with the optimized cutoff and 13 with either simpler
method. For B = 4, choosing the best simple bound at every n and
optimizing binomial power instead gives k = 9 at n = 10.
We have not counted outcomes for these alternative partitions.

## Questions and comparisons

Use all and only the 933 existing fixed rosters of the earlier
study. No new measurements or reclassification of the original
confirmations. Keep the same targets and behavior vetoes. Analyze
the complete rule at nominal values. Preserve all 2,088 original
opportunities in the denominator. At each n uniformly choose n
rows and take the remaining N−n as the target. The latter has a
different size across n. A strict majority in 19 requires ten
votes while in 20 it requires eleven. We do not assume the same
difficulty across different sizes.

* For each n from 1 to the cap of 14 for pairs and 29 for
  singletons, calculate both bounds. Call **Simple** the smaller
  of the two k values from the union over columns and the
  width-independent bound. Call **Optimized** the cutoff from
  minimizing over all admissible crossing positions. Both are
  fixed before the draw. Record abstention at unaffordable risk,
  with no simulated measurements. Use exact combinatorial counts.
* **Primary equal-cost comparison.** Spend the full affordable
  cap for both methods. What is the difference in expected
  numbers of supported reports? Also report unsupported reports,
  the count with a smaller k and the fraction of all rosters
  where the improvement occurs. Show all costs. Compare to
  the single-column lower bound on k. No claim of optimality
  where they differ.
* **Sensitivity to budget.** Save the entire count curve, with
  results at one and two requests below the maximum as adjacent
  controls. Separately choose n by maximizing the single-column
  binomial probability of passing at 80% support, breaking ties
  in favor of smaller n. Use only n, N and the precomputed k
  for this design. This is the same working model for power as in
  the original study. It is not assumed for validity or estimating
  actual support. Count those returns and costs as well.
* No independence, population significance or claims of more
  deployments. Check the exact counts against the previous study
  at the original n. At each design verify the error bound and
  compare with the scalar lower bound. The nominal cutoff is used
  for all levels, even though only one is analyzed here.

