# Does the matched change remain the best one to remove?

21 December 2026 UTC. Exploratory analysis specified before the first
source builds in the three four-member rollups. We know the archived
flags, source edits, some repetitions on official builds and results
from other work on #165760. The selection and workloads in [the main
plan](PLAN.md) and [the comparison cases](../controls/PLAN.md) stay fixed.
The following test uses the same 16 states. It does not consume a second
set of measurements.

## Question and contrast

A recommendation to investigate i before j may depend on which other
changes are in the build. For a given flagged configuration, let y(S) denote
its local instruction count with exactly the members in S applied to P.
Write W for the full roster. In a build T containing both i and j, removing
i saves more instructions than removing j exactly when

    y(H + i) > y(H + j)       with H = T \ {i,j}.

There are four such H in a quartet. Both builds include the same other
changes. With H empty this compares the two additions to P. With H full
this compares removing i or j from W. The two intermediate comparisons
have just one other change present. The sign of a contrast is meaningful
even when both removals increase cost. We test the savings separately.

## Fixed comparisons

* Include all 22 original rising instruction flags (14, 4, 4 by rollup).
  Exactly 13 have one matching increase and nine have none. The decreases
  on the bitmaps and include-blob configurations are not positive matches.
  The four protected improvements are outside this question.
* On each of the 13, compare the matched change against each of the
  three other members. Report whether it wins all three comparisons on
  P, all three at W, and all 12 throughout. Use strict inequalities on
  medians. Keep ties separate. Report whether reversing the order between
  the endpoints ever occurs and whether any intermediate comparison
  disagrees despite agreement of the endpoints. Show how often removing
  the matched member actually saves at least 0.2% of W, and how often
  it does so while beating all three alternatives at W. A cost-only
  recommendation can still damage functionality.
* In #162859, B and C tie for the largest archived match count. Report
  cases outside each leader's coverage separately. Keep both assignments
  even if the total differs. Do not pool them as distinct configurations.
* For all 22 keys give the identities of the best removals from W, the
  highest-cost singletons on P, the background-stable winners, if any,
  and the possibility of saving 0.2% of W by one deletion. Include keys
  where W does not violate the 0.2% cap over P. For unmatched keys a
  successful removal remains possible.
* Report the 0.2% saving contrast as an inclusive threshold. Also repeat
  at 0.1, 0.5 and 1%, require separation across all three observations
  on each side, and substitute the final W rebuild in the comparisons
  that use W. The six ordered-by-letter pairs on each input provide
  the complete comparison record, including negative results.

A count of winning contrasts describes these measured states. A quartet
provides neither 16 independent examples nor 12 independent replications
of a match. It remains possible for the archive and local ranking to differ
because of the toolchain, measurement procedure or selected inputs.
