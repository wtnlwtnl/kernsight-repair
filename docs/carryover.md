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

## Certified thresholds and counterexamples

The [rational certificates](../results/carryover/proof.json) include
the interval endpoints, both count totals, the probability masses
of the lower examples and power at an i.i.d. alternative. The upper
bounds below are rounded **up**. The two witness columns report
attained null rates, not worst-case estimates. All bits have marginal
probability one half in those constructions.

| Rows | Original | Witness at original | Robust | Mean intervals | Uniform upper bound | Witness one vote below robust |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 13 | 10 | 17.1875% | 12 | 7 | 4.604% | 5/64 |
| 16 | 12 | 17.96875% | 14 | 8 | 4.518% | 9/128 |
| 26 | 18 | 17.95654% | 21 | 8 | 4.430% | 235/4096 |

For 13 rows, just six pairs of duplicate fair votes followed by
one independent fair vote already give a 1/16 chance of reaching
11. No effect beyond adjacent positions is needed for this simpler
counterexample. Increasing the threshold has a cost. At independent
0.8 votes, one true condition is accepted with probability 0.747
versus 0.234 for 13 rows, 0.798 versus 0.352 for 16 rows and 0.941
versus 0.578 for 26 rows. These are individual powers. Requiring
multiple claims can be harder still.

## What the stricter rule gives up

Entries are **supported / issued**. Every term denotes the same
frozen proposal with its original assessment and cutoff on the
assessment. Only the confirmation cutoff changes. The image groups
are the original dense image recordings. The separate six-period
randomized experiment has a different schedule.

| Trial group | Releases | Complete, original | Complete, robust | Fixed, robust |
| --- | ---: | ---: | ---: | ---: |
| Discovery | 336 | 156 / 159 | 119 / 120 | 101 / 102 |
| Repeat | 336 | 179 / 183 | 145 / 145 | 118 / 118 |
| One call | 336 | 152 / 155 | 115 / 117 | 91 / 93 |
| Linked images | 120 | 64 / 66 | 57 / 58 | 43 / 44 |
| Separate images | 120 | 58 / 59 | 51 / 51 | 40 / 41 |
| Sakila | 960 | 37 / 39 | 26 / 26 | 26 / 26 |
| DuckDB | 56 | 2 / 2 | 1 / 1 | 1 / 1 |
| Two-candidate pipelines | 288 | 19 / 20 | 16 / 17 | 16 / 17 |

Across the 2,264 three-candidate trials, the change removed
11 of 15 unsupported complete reports but also 134 of 648 supported
ones. At the anchor it reduced support from 761/772 to 626/631,
and for five points of simultaneous variation from 576/593 to
450/455. The fixed comparison fell from 467/477 to 420/425.
Repeated routines and overlapping releases prevent a population
interpretation. A withheld, supported report need not have been a
true population claim. Nor do four assessment failures among 518
returns measure a trial-level false-report rate.

## Use and reconstruction

Choose the dependence assumption before measuring. To use the
[adapter](../kernsight/carryover.py) on an original plan, call
`p = carryover.robust(p)` **before** requesting its confirmation
rows. Collect all its bindings in all rows. Use
`p.confirm(fresh, guard)` as usual. The adapter refuses unproven
horizons or a reduction in an existing vote threshold.

~~~sh
python -m pytest tests/test_carryover.py
python scripts/carryover_study.py --out results/carryover --verify
~~~

The script checks each offered mask and the reported radius against
an [independent enumeration](../scripts/deadline_reference.py).
The [summary](../results/carryover/study.json) keeps results for
each target and source separately.
