# When a measurement affects the next one

## Scope and frozen comparison

The original [deadline study](deadlines.md) assumes independent,
identically distributed confirmation rows given selection. On a
fixed benchmark suite the inputs can vary enormously. In a single
process the preceding request can also warm the next one. These are
different violations. This study changes only the evidence required
from the confirmation rows. We know the original results and the
execution order studies. We have checked candidate thresholds on
synthetic distributions. We have not computed the stricter results
on the stored trials at the time of writing this section.

Use the [waiver roster](waivers.md) of 2,264 trials. Keep every
release, input order, alarm, pilot, assessment, invalid output and
edge check. Use all 13 or 26 confirmation rows of the original
three-candidate protocol, in their original selected order. Include
the 16-row, two-candidate design in the mathematical check. For
the empirical comparison include the two-candidate pipeline group
from the [original replay](deadlines.md) as a separate group.
Do not use adaptively shortened measurements. Evaluate both the
conditional rule and the original constant anchor action over all
deadline subsets. Count issued and subsequently supported reports
at the anchor, across every deadline subset and across five points
of simultaneous variation. For the constant action count complete
reports at the starting numbers. Verify that every stricter report
is a restriction of the original. Count how many complete reports
we withdraw that would and would not pass assessment. Never select
a procedure based on these observations. Every comparison is a
sensitivity analysis on known data.

## What is the claim?

Fix a selection history including a pilot, an assignment and the
exact **dense** schedule of n fresh rows. The success probability
of a timing condition in this note is the average of its n marginal
vote probabilities, conditional on that history. It is also the
probability of success on a uniformly chosen position of a new run
of this schedule under the same law. The randomization, warm-up,
order and context belong to that law. A simple realization uses
independently shuffled variants for each predetermined request, with
potential outcomes fixed given the current and previous shuffle.
Independent innovations local to those same positions are allowed.
We do not assume all collected data have this structure. Reusing
an input across phases, global shocks, feedback in the workload,
or a queue retained for many requests can violate assumptions.
This is neither a claim on new traffic nor an adjustment for
examining many releases.

A false report at the nominal target or any radius contains a
condition with mean vote probability at most one half. Fix a
witness at the first false level before inspecting any votes.
With the original fixed testing sequence, every larger report
requires acceptance of this same condition. It suffices to
bound that one's upper tail at 0.05. The same argument applies to
the constant procedure separately. Within one row, no independence
is needed between versions, stages, valid hits or valid misses.
A wrong output cannot support a timing miss.

## Different requests

Under independent votes with possibly different probabilities,
let X count successes in l positions with total mean x. For
integer t with t−1 ≥ x,

    Pr(X ≥ t) ≤ Pr(Bin(l,x/l) ≥ t).

This is the upper-tail part of
[Hoeffding (1956)](https://doi.org/10.1214/aoms/1177728178)
as restated in Theorem 2.1 of
[Tang and Tang](https://arxiv.org/pdf/1908.10024).
The ordinary cutoffs 10/13, 12/16 and 18/26 therefore apply to
the mean target under independence. Identical difficulty is
unnecessary. This observation uses a classical result.

## One position of carryover

Allow arbitrary dependence between odd and even positions, but
require mutually independent votes **within** the odd positions
and likewise within the even positions, conditional on selection.
One-step effects as just described suffice. More generally the
assumption includes any 1-dependent sequence after conditioning.
Even distant cross-parity dependence is allowed. A lack of sample
autocorrelation cannot establish this condition.

Let a and b count odd and even positions, X and Y their vote
totals. Their unknown expectations x and y satisfy x+y ≤ n/2
under the null. By enlarging the means we may work on x+y = n/2.
On each interval L ≤ x ≤ R use bounds R and n/2−L for the
two means. For any integer u,

    Pr(X+Y ≥ k) ≤ Pr(X ≥ u) + Pr(Y ≥ k+1−u).

Use a zero bound for an impossible event. Apply the previous
binomial bound on a component only where the threshold minus
one dominates its upper mean. Otherwise bound that component
by one. The split may be chosen separately for every mean
interval in the proof. The reported test uses only k. Neither
the data nor the unknown means determine a split used in the
test. A partition covering all possible allocations proves
uniform validity without rounding.

For sharpness within this model, fix one allocation and take
binomial marginals, i.e. equal probabilities within each parity.
Minimize the last sum of tails over u, including the trivial
bound one. For these discrete marginal counts this is attained
by coupling the upper tails in reverse order over the desired
mass, a finite version of the
[Makarov bound](https://doi.org/10.1137/1126086).
Equivalently, match the smallest count on one side to the largest
available count on the other, discarding the small count if their
sum falls short. If it succeeds, exchanging two matched edges
cannot hurt the optimum since the displaced larger left count can
replace the smaller one. Distribute each resulting count uniformly
over subsets of its parity. Every vector with j ones in that parity
now has probability p^j (1−p)^(l−j), so its bits really are
independent. This construction may couple far-apart positions.
It proves a lower bound for the parity model, without claiming
optimality specifically for processes with only adjacent dependence.

At each of n = 13, 16 and 26 archive both a rational interval
cover for the accepted cutoff and an explicit rational coupling
exceeding 5% at one fewer vote. Also report what is possible
under the original cutoff. Optimality concerns deterministic
upper thresholds on the total, keeping the request count and
mean target fixed. More information or a different statistic
could change the answer.
