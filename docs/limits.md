# How much evidence can the budget buy?

The proposed action can be small even when the release is large. This
note asks how the cost grows with **action size** when there is no
assumption of monotonicity or additivity. It is an analysis developed
after inspecting the first mixed, linked and native results. It does
not retroactively explain the choice of 80 executions.

## An explicit family of experiments

Give the verifier its candidate S for free, with s members. There are
m = 2^s − 1 conditions for [level two](grades.md), one success by S
and one observed miss by each proper nonempty subset. Fix a job-only
target. Use an unchanged time of 100, a ceiling of 120 and the usual
20% margin. Set a successful duration to 50, a failed one to 100.
All outputs agree. In each request draw m independent Bernoulli variables,
one per condition. For the nominee a one gives the successful duration.
For every other nonempty set a one gives the failed duration. Draw
requests independently. Outside observations, including the preceding
alarm, are fixed and reveal no hidden bit. Other actions, if available,
are uninformative. This is a valid family of response distributions
when interactions are unrestricted. No fitted parameters or project
latencies enter the calculation.

Under P all coordinates have success probability p, say 0.8. Under Qj
only coordinate j has probability 0.5 in place of p. Every Qj makes
the stated level-two claim false. At the boundary a subset may tie,
so this question is specifically about **positive evidence for each
miss**. It is stronger than merely observing an absence of a smaller
qualifying set. Use the event E that the verifier issues a level-two
or stronger timing claim. Require P(E) at least b and Qj(E) at most
a for all j, with 0 < a < b < 1. No retention after a separate veto
is needed for this timing question.

### A lower bound allowing adaptive arm choices

Write d(x,y) for binary relative entropy. Every observation of j contributes
d(p,0.5) in expected log likelihood ratio between P and Qj. Every other
observation contributes zero. For a procedure with a finite budget the
chain rule gives E_P[Nj] d(p,0.5) for the full transcript. The distribution
of a chosen query given the past is the same rule under both measures.
This is the usual change-of-measure argument in
[Kaufmann, Cappé and Garivier, JMLR 2016, Lemma 1](https://www.jmlr.org/papers/v17/kaufman16a.html).
Retaining just event E cannot increase divergence. Since P(E) ≥ b > a
≥ Qj(E), monotonicity yields

    E_P[Nj] ≥ d(b,a) / d(p,0.5).

This bounds observations of **each** condition. A matched request here
requires one control and can reveal at most one vote per configuration.
Consequently the number of control executions is at least max Nj and
the expected total number of executions is at least

    2^s × d(b,a) / d(p,0.5).

If controls are free, replace 2^s by 2^s − 1. Repeating an observation
of the same latent vote gives no information. Even an unequal allocation
with early rejection is subject to this mean cost on P. The claim is
about the oracle returning only queried outcomes. Code semantics,
structural assumptions, or covariates revealing unobserved votes change
the problem. In particular we make no universal claim about the cost of
program analysis or finding *any* effective singleton.

### A tighter power ceiling for complete blocks

With B executions, complete blocks allow n = floor(B/2^s) observations
per arm. A method stopping within this fixed array is a function of it
and possibly an independent seed. Under Q, a uniform mixture over the
Qj, it must have Q(E) ≤ a. Relax all other constraints. By the
Neyman–Pearson lemma, the largest possible power against P is obtained
by taking outcomes in decreasing P/Q order, with fractional acceptance
at the last tie. No test under the original constraints can do better.
A procedure that can skip individual configurations and use the savings
to observe **additional** requests is outside this complete-block bound.

At p = 4/5 and coordinate success counts x1,...,xm, the likelihood
ratio Q/P is proportional to the sum of 4 raised to n−xj over j.
Each labeled count tuple has P mass

    product_j binom(n,xj) × 4^(sum_j xj) / 5^(mn).

Under Qj multiply this by (5/2)^n × 4^(-xj). Permuting coordinates
leaves P and Q unchanged. Enumerate the binom(n+m,m) sorted count
tuples with multiplicity m! divided by the product of the factorials
of tie counts. Accumulate the two exact rational measures by likelihood
ratio. The verifier checks that both sum to one. The test suite also
enumerates all labeled bit strings on small instances.

Crucially, the resulting most powerful rule for this **relaxation**
is not presented as valid for a composite null where other conditions
may have arbitrary success rates or dependencies.

## Numerical consequences

[Reproducible table](../results/power.json). Set B = 80, a = 0.05 and
p = b = 0.8. The cost floor refers to a target power of 0.8 with
adaptive sampling. The next two power columns use the 80-execution cap
for a known nominee. The last column gives the attained probability of
a level-two claim under P with the [single-condition design](grades.md).
For m conditions under P this is the marginal binomial power raised
to m. Neither calculation charges for selection.

|Members|Conditions|Mean cost floor|Full blocks|Power ceiling, full blocks|Power of fixed count rule|
|---:|---:|---:|---:|---:|---:|
|1|1|19.78|40|0.9934|0.9921|
|2|3|39.56|20|0.7660|0.6519|
|3|7|79.13|10|0.3110|0.0082|
|4|15|158.26|5|0.1318|0.000000054|
|5|31|316.51|2|0.0757|0|

Two implications matter for interpreting the experiments. First, the
power of a single binding constraint need not approximate the probability
that a compound action passes. Second, larger actions can be extremely
hard to validate even when their identity is supplied. More structure
or a different claim could help. These numbers describe one independent
coordinate model. Perfect correlation could make the many conditions as
easy as one, and arbitrary drift could invalidate all of these tests.

Run the calculation with no software benchmarks or downloads.

~~~bash
python scripts/power_study.py --root results --verify
pytest tests/test_limits.py
~~~
