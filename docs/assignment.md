# What does the random order tell us about the size of a gain?

## Scope and timing

This is an additional analysis of **known** outcomes. We have seen
all discordances and sharp-null tests in [physical execution](physical.md),
[Chinook grouping](grouping.md) and [the Sakila replication](schedule-transfer.md).
Before computing effect intervals, include all three binary primary
contrasts with pairwise randomized order. Also include Rule versus
Switch and Rule versus Repeat in the image study, as secondary and
negative controls. Do not treat them as independent evidence or make
any best-of-many comparisons. Report separate 95% intervals and a
conservative simultaneous family of five at 99% each. We will not
select the level from the findings.

The endpoint on images is a complete decision with assessment
support at the stated target. The endpoint on databases is agreement
with the designated dedicated run at the previously reported level.
A dedicated run is a reference measurement, with its own error.
Positive means a gain by Rule or by grouping eight requests.

## Target and assumptions

Condition on the two positions and the order of all other periods
in each job. The remaining assignment is a separate fair swap for
each job with both periods. Cases without a proposal receive zero
for either assignment. Keep these in the denominator. Let $d_i(0)$
and $d_i(1)$ be the difference of the two methods' binary outcomes
under the respective orders, always subtracting the comparator's
outcome from the same named method. The finite target is

$$
\theta = (2N)^{-1}\sum_i [d_i(0)+d_i(1)].
$$

A job may react differently in the two orders. In particular the
assessment or dedicated run after those positions may itself be
affected. That is part of the contrast. No direct effect on a
separate production deployment is identified. We assume a job's
two potential scores can be held fixed when only another job's
swap changes. The assumption would fail, for example, if the
extra duration of one order changes contention for a later job.
The designs use independent per-job schedules on a shared machine,
which does not rule out that failure. No iid outcomes or random
sampling of projects are needed. The coverage concerns repetitions
of these particular assignments, conditional on all other factors.

## Inverting a test of a completed table

The principle follows randomization inference with binary outcomes
([Rigdon and Hudgens](https://doi.org/10.1002/sim.6384),
[Li and Ding](https://arxiv.org/abs/1509.07138),
[Aronow, Chang and Lopatto](https://arxiv.org/abs/2305.09906), §1).
Their complete randomization formulas are not used. Here a random
unit is a pair of positions with a signed score in {-1,0,1} and we
can enumerate a small set of counts. No assertion that inversion
itself is new.

Observe one difference $d_i$ per job and write $d'_i$ for the
unobserved difference if swapped. For a candidate completion put
$S=\sum d_i$, $R=\sum(d_i-d'_i)$. Thus $2N\theta=2S-R$.
Let $a$ count opposite signs, $|d_i-d'_i|=2$, and $b$ count
changes by one. On this completed table, $R$ has the same distribution
as the sum of $a$ fair signs of magnitude two and $b$ of magnitude
one. Its integer weights are the coefficients of
$(1+x^2)^a(1+x)^b$ at powers $j$ for residuals $2j-2a-b$.
Reject the completion when the two-sided tail at $|R|$ is at
most $\alpha$. Include equality in the tail. Take the smallest
and largest $2S-R$ among surviving completions and divide by $2N$.
If the true target is excluded, its true completed table was
rejected. Conditional noncoverage is therefore at most $\alpha$.
The interval may be conservative. A sharp-null sign test cannot
by itself supply this interval.

## Computing feasible residuals

Let $w,l,z$ be the counts of wins, losses and ties among the
randomized jobs. Other jobs have a fixed difference of zero.
Enumerate $a$ from zero to $w+l$ and $b$ from zero to $w+l+z-a$.
For the $a$ opposite signs take $u$ from wins and $a-u$ from
losses. For the $b$ differences of one use $r=\min(z,b)$ ties
and $c=b-r$ non-ties. This restriction loses nothing. If a tie is
unused and a non-tie changes by one, move that change with its
sign to the unused tie. Restore the non-tie to its observed value.

Among the $c$ non-ties let $v$ be wins. The feasible integers range
from $\max(0,c-l+a-u)$ to $\min(c,w-u)$. Let $t$ of the $r$ ties
contribute positively. Then

$$
R=4u+2(v+t)-2a-b.
$$

For fixed $a,b,u$ all values between the extreme residuals in steps
of two are attainable. It suffices to intersect this progression
with the central nonrejection region. Compute coefficients by
integer addition. Check against direct enumeration of swapped
outcomes and assignment bits on small panels, including imbalance,
all ties, inactive cases and exact tail ties. Report end points as
integers in units of $1/(2N)$ before rounding.

## Reconstructed intervals

All entries are differences in percentage points. The interval includes zero across the
identical Rule and Repeat procedures.
The final column uses Bonferroni across these five contrasts, with
at least 95% joint coverage under the stated assignment assumptions.

|First minus second|Assigned / total|Wins / losses|Observed|95% marginal|Five together|
|---|---:|---:|---:|---:|---:|
|Rule − Fixed|65/120|18/0|15.00|[5.83, 23.33]|[3.33, 25.42]|
|Rule − Switch|65/120|6/1|4.17|[−3.75, 12.08]|[−5.83, 14.17]|
|Rule − Repeat|65/120|3/3|0.00|[−7.50, 7.50]|[−10.00, 10.00]|
|Eight − one, Chinook|195/195|11/2|4.62|[−3.08, 12.31]|[−5.64, 14.87]|
|Eight − one, Sakila|579/579|90/12|13.47|[8.38, 18.57]|[6.82, 20.12]|

The image gain over a fixed decision remains positive. We cannot
resolve an average advantage over a one-stage switch. In Chinook
the sharp-null sign test gives 0.02246 even though the interval
for the order-averaged difference spans zero. Heterogeneous gains
and losses could cancel. A zero mean and no effect on any position
in any job are different hypotheses. The Sakila interval stays
positive under both reporting choices. The two tests do not
establish that eight is the best group size.

The [stored integer limits and attaining tables](../results/assignment/study.json)
can be checked with the [implementation](../kernsight/assignment.py)
and [tests](../tests/test_assignment.py). The test suite checks
all observed win/loss counts up to five jobs by enumerating the
missing scores and every swap, then larger cases at both reporting
thresholds. It also checks the frequency of noncoverage for every
four-job potential score table under all assignments at three
attainable risk cutoffs.

~~~sh
python -m pytest tests/test_assignment.py
python scripts/assignment_study.py --root results --out results/assignment --verify
~~~

This last command starts from the three summary files. Reconstruct
those from their underlying rows using [the offline
checks](reproduce.md) before using the intervals.
