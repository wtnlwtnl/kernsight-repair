# Checking additive explanations without fixing their coefficients

[Plan](ADDITIVITY.md) · [Exact checker](../src/additivity.py) ·
[Tests](../tests/test_additivity.py)

## A four-state example

On the unused-warnings input in #165760, keep A fixed and toggle B
and C with D removed.
The entries are medians of three instruction counts. Row names use
the notation of the [source experiment](../factorial/PLAN.md).

| First pair | Instructions | Second pair | Instructions |
|---|---:|---|---:|
| A-010 | 1,372,880,203 | A-000 | 1,370,975,497 |
| A-100 | 1,378,270,759 | A-110 | 1,377,027,012 |
| Sum | 2,751,150,962 | Sum | 2,748,002,509 |

The two sums use A twice, B and C once each and D zero times.
An intercept plus four additive effects therefore predicts identical
sums on these pairs, regardless of the fitted weights. The measured
difference is 3,148,453 instructions. Some prediction on these four
states must err by at least 3,148,453 / 4 instructions, or 5.73 basis
points of the pre-merge reference. Even allowing all four counts to
vary over their three runs leaves a difference of at least 3,148,449.

This observation only concerns the compiler versions at hand. A
different build can change code layout. The argument neither attributes
the discrepancy to the semantics of B or C nor shows that decisions
under the 20 basis point cap must disagree.

## Exact check

Write a design row `x_s` as a constant 1 followed by the four presence
bits. Only the 16 original combinations enter this check. Let `[l_s,h_s]`
be one version's observed range, possibly a single median. Define
the minimum possible maximum distance from a linear predictor to those
intervals by the following small linear program.

$$
\min_{\beta,\,t\ge 0} t
\qquad
l_s - t \le x_s\beta \le h_s+t \quad \text{for every }s.
$$

The vector of coefficients is unconstrained in sign. If a signed vector
$c$ satisfies $\sum_s c_s x_s=0$, the smallest possible weighted
difference across the intervals is

$$
d(c)=\sum_{c_s>0} c_s l_s+\sum_{c_s<0}c_s h_s.
$$

For any such nonzero vector we have $t\ge d(c)/\sum_s|c_s|$.
The sharp value is the largest of zero and these lower bounds. To see
this, give the lower and upper inequalities nonnegative multipliers
$u,v$. Minimizing the Lagrangian over the free coefficients forces
$\sum_s(u_s-v_s)x_s=0$. Minimizing over nonnegative $t$ requires
$\sum_s(u_s+v_s)\le 1$. The resulting objective is $u^\top l-v^\top h$.
Removing simultaneous positive mass on the same coordinate preserves
feasibility and cannot decrease the objective. Strong duality applies
because a sufficiently large $t$ is feasible and zero is a lower bound.

If a positive optimum exists we can choose a basic optimal multiplier
with total mass one. There are at most five independent balance equations
and one normalization, so at most six nonzero weights are needed. After
removing common mass, the support is minimally dependent. Otherwise a
second null direction on those coordinates could preserve the normalized
signed balance and perturb the point in both directions, contradicting
extremality. The checker enumerates every such support via signed minors,
divides by the greatest common divisor and considers both signs. There
are 100 supports of size four, 160 of size five and 1,088 of size six.
Testing only four-state faces is insufficient. For a 200-count change
at just one vertex of an otherwise constant cube, a face gives 50,
while a weighted comparison of that vertex and its opposite with the
four neighbors gives 75. Predicting the perturbation as 125 minus 50
times Hamming distance attains 75.

## A different question about thresholds

At a fixed cap we ask whether a single affine score could classify the
states labeled as passes and failures. Treat the threshold as part of
the intercept. In the range analyses ignore every ambiguous state.
A comparison to itself passes. No restriction connects the score for
one input to the scores for other inputs.

A separating score exists exactly when the convex hulls of the passes
and failures are disjoint. An intersection amounts to two nonnegative
weighted averages of the presence bits with the same value. Multiplying
through by common denominators yields one of the signed balances above,
or a positive combination of them. A minimal intersection witness uses
at most six states by the same basic-solution argument, now restricted
to the known signs. Empty classes are trivially separable. This is the
classical threshold-function problem. See [Chow
(1961)](https://doi.org/10.1109/FOCS.1961.24). The experiment applies
the criterion to measurements. It makes no claim of a new separation
theorem.

For example, on the debug object task the 0.1% cap on 36,994,635
instructions allows at most 37,031,629. Z-010 and A-000 pass on medians,
while Z-000 and A-010 fail. Each pair has exactly one A, one C and no B
or D. No additive score can classify all four medians correctly.
Allowing measurements to range over the triplicates leaves insufficient
fixed labels to make this argument. The example also disappears at 0.2%.

## Recalculation

From `rollups/` run `python -I -S` only for scripts designed to be
standalone. The command `python -S src/additivity.py` needs only the
standard library. With the scientific dependencies installed,
`python src/additivity.py --lp` independently solves the original
approximation program and checks strict separation by placing the two
classes at scores of at most −1 and at least +1. The two margins are
without loss of generality on a finite separable set.

* `controls/results/additivity.csv` contains each rational result and
  a witness when positive. Entries of the form `weight*state@count`
  show the lower endpoint on the high side and upper endpoint on the low side.
* `controls/results/separability.csv` gives the number in each class,
  number with ambiguous labels, and any strict contradiction. For a
  comparison of the reference with itself, equality takes precedence.
* `controls/results/summary.csv` lists the residual distribution and
  counts of contradictory label sets. The cost columns repeat across
  thresholds. The two modes share three workloads. The `rebuild`
  analysis enlarges the whole-version interval only where another build
  exists for that same input and output mode. The `extra_W` field records this.
