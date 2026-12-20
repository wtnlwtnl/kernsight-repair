# From a timing experiment to an expected false fraction

See [design and results](batch.md), [paired orders](order-range-proof.md)
and [the integer implementation](../kernsight/batch.py). Three statements
play different roles. A marginal bound on a wrong level and a selection
rule give protection for **arbitrary dependence across experiments**.
A coupling shows when this protection is sharp. A separate computation
under **independence across experiments** describes how often the
procedure would answer in a particular published table.

## What is being tested?

Fix M roster slots. Each slot can return at most one report.
Assign each offered level a finite list of assertions and include
all earlier assertions. Nominate the actions and the list before
confirmation, possibly after observing a pilot. Per slot, fix its
horizon, order model and table using only information for which
its subsequent evidence guarantee is valid. Include all vetoes,
abstentions and unavailable slots as silence. Any additional veto
that can discard a report must be applied **before** batch selection.
Removing correct reports after selection could increase the false
fraction. One may instead recompute selection with vetoed slots
kept as silent members of the original roster.

A timing report is wrong if any assertion it makes is false.
For ordered levels let $X$ be the **largest vote count at a
false level** or zero when no such level is available. No procedure
can see this random variable in general. We only need upper bounds
$T(k)$ on $\Pr(X\ge k)$, conditional on the slot's design. Write
$T(0)=1$ and $T(n+1)=0$. We never accept counts $k\le n/2$ and
can use one for all their tails. Vetoes can only lower $X$.

### Independent rows within an experiment

The truth of each assertion is fixed conditional on the design.
Use the minimum count over all required successes including
valid misses. At the first false level choose a deterministic
false requirement. Every false level having at least k votes
requires at least k successes there. Under iid fresh rows that
condition has success probability at most one half. Thus

$$
 T(k)=2^{-n}\sum_{j=k}^n {n\choose j}.
$$

If no level is false the bound holds vacuously. This does not
require independent clauses in a row. Count the entire vote of
a workload at once. All levels here use the half target.

### Past execution orders may affect the next request

One vote requires **all** hits and valid misses together for a
fixed rule at that level. A joint majority implies the required
separate majorities. The target is a strict majority among the
two potential responses at each of the n histories reached,
pooled across histories. It is not an assertion about a particular
orientation. Stop neither on success nor on failure, except to
void the slot. Require a concealed fresh fair order at each step,
with the two potential responses fixed before its draw.

With L nested radii and $d=2k-n>0$, [the injection](order-range-proof.md)
gives

$$
 T(k)=2^{-n}\sum_{h=d}^n
 \min\left\{{n\choose h},L{n\choose h-d}\right\}.
$$

Indeed, orient each hidden bit toward the higher joint endpoint.
A false majority with k observed successes requires at least d
more observed successes than unobserved ones at its radius.
Among paths with h high faces, flipping disagreements until the
first passage to d embeds the bad paths for one radius into the
paths with $h-d$ high faces. Sum over radii inside each class
and cap by the class size. This permits different false radii on
different histories, where the independent-row first-false
argument would fail. For the caps used here these bounds decrease
in k. At fixed h the cap is already met while $h-d\ge n-h$ and
the second count decreases thereafter.

## Selection theorem

Write $M+1$ in code for infinity. Let $r_i(k)$ be a nonincreasing
table of minimum required return counts in $1,\ldots,M$ or infinity
for slot i. Put $w_i(k)=1/r_i(k)$ with $1/\infty=0$.
For every design that can occur, require

$$
 M\sum_{k=0}^n w_i(k)\big(T_i(k)-T_i(k+1)\big)\le\alpha.
$$

Take the largest $R$ such that at least R slots have any offer with
required count at most R, or zero if none qualifies. If more than
R qualified at R, their count would itself be feasible. Thus
exactly R slots qualify. In each take its largest qualifying
endpoint. Let $I_i$ indicate that slot i returns a wrong report.

**Claim.** $\mathbb E[\sum_i I_i/\max(1,R)]\le\alpha$.

If $I_i=1$, then $R\ge r_i(k)$ for some false level of count k,
so $I_i/\max(1,R)\le w_i(X_i)$. Otherwise the inequality is automatic.
By monotonicity and summation in increments, conditional on the
slot's design,

$$
 \mathbb E[w_i(X_i)]
 = w_i(0)+\sum_{k=1}^{n}(w_i(k)-w_i(k-1))\Pr(X_i\ge k)
 \le\sum_{k=0}^{n}w_i(k)(T_i(k)-T_i(k+1)).
$$

Remove the conditioning separately and add across slots. No
independence across releases or restriction on their number of
true assertions is needed. We do need the stated individual
bounds. An engineer cannot adapt a slot's assigned trial to
information from another slot in a way that invalidates them.

This is self-consistency as in [Wang and Ramdas, Proposition 2
and the discrete criterion in Proposition 4](https://arxiv.org/abs/2009.02824).
The unobserved envelope variable $Mw_i(X_i)/\alpha$ has expectation
at most one. Compare selection of confidence statements in
[Xu, Wang and Ramdas, Definition 6 and Theorem 2](https://arxiv.org/abs/2203.12572).
We adapt these principles to timing claims and the order bound.
An offer can be extended to more levels if the *same* inequality
continues to hold for the relevant X. There is no multiplicity
discount for looking at the results of several distinct methods
and then choosing one.

### A necessary condition for one homogeneous case

Take a common fixed n, a single level and an identical monotone
table r in each slot. Let $p_k={n\choose k}/2^n$ and
$C=M\sum_{k:r(k)\le M}p_k/r(k)$. Among all joint laws with
iid rows within each slot, the worst expected false fraction is
exactly $\min(C,1)$ for these single tests. The result specializes
the generalized Hommel inequality and its extremal construction
in [Lehmann and Romano (2005), Lemma 3.1](https://arxiv.org/abs/math/0507420)
to discrete vote counts. Here is a realization with actual
timing conditions.

Fix a singleton action. On each input the installed version takes
300 units, the reference 100. The action takes 100 or 300 with
equal probability. All outputs are valid. A 20% saving and the
150-unit cap are both satisfied exactly on the first outcome.
The strict majority claim is false on every slot. In the
degenerate case $C=0$ there can be no selection. Otherwise put
$b=\min(1,1/C)$. With disjoint probabilities
$bMp_k/r(k)$ for finite r, choose k, choose r(k) slots uniformly
and put k successes in each chosen slot. With the remaining
probability choose no slots. The forced marginal mass at k is
$b p_k$ for each qualifying k. Each unforced slot receives a
count from the normalized residual mass, subtracting the forced
mass only at qualifying counts. A zero residual leaves no slot
unforced. When $C\le1$ an unforced slot cannot qualify. When
$C>1$ some slots are forced with probability one. Finally place
the successes uniformly among the n positions of each slot.
Each slot separately has independent fair rows, since every
binary string of length n has probability $2^{-n}$. Every
selection is entirely wrong and the probability of selection
is exactly $\min(C,1)$.

This shows why one cannot always reduce a required size by one,
even though a given empirical collection looks conservative.
It says nothing about tightness for a menu of adaptive orders,
mixed horizons, independent slots, or a specified finite data set.

## Tables and checks

* A fixed Bonferroni cutoff is feasible by telescoping. It also
  bounds the chance of any timing error in the batch. The
  unadjusted per-release option has no such property.
* The harmonic table uses $H_M=\sum_{a=1}^M1/a$. For a uniform
  variate U the expected reciprocal of $\lceil MH_M U/\alpha\rceil$
  truncated to zero above M is $\alpha/M$. Replacing U by a
  valid discrete tail value is conservative by monotonicity.
* The spread algorithm raises a common multiplier only at
  breakpoints where an integer threshold changes. Tied ratios
  change together. It terminates since the all-infinite table
  costs zero. It is the first feasible allocation on that path.
* For the fill, first charge all levels of the initial table.
  At k, going from n downward, refund its previous charge.
  With remaining allowance B and mass $p_k=T(k)-T(k+1)$ the
  smallest finite threshold meeting the budget is
  $\lceil M p_k/B\rceil$ for positive B and positive mass.
  Also require at least 1 and the previously fixed threshold
  for $k+1$. Treat zero mass as free and zero allowance with
  positive mass as a refusal. The original threshold is still
  feasible with stronger bins already improved. This preserves
  the original offers. Starting from all refusals gives the
  strongest-first variant. Neither procedure optimizes yield
  across data sets.

[Exact tests](../tests/test_batch.py) enumerate small step-up
decisions, check the path counts and exercise mixtures of
horizons. All decisions use integer or rational arithmetic.


## Yield under one independent sampling model

The preceding bound holds regardless of dependence between slots.
To **illustrate yield**, use independent draws of the ten workloads
in all roster slots as specified in the [design](batch.md).
The statistics below pertain to the published finite table with
these probabilities, including its ties and transformations.

### Per-slot law

Enumerate the pilot's ordered workload names and count coincident
proposals. For each proposal the [finite method](multi-operation.md)
counts confirmation sequences with at least k successes in every
required clause. Subtract the count at $k+1$ to get the mass
whose minimum is exactly k. Keep the truth bit from the whole
finite population. Fewer votes than the original point cutoff
can never qualify under the tables compared. Store the missing
probability as silence. Scale a 13-draw count to 26 positions by
multiplying by $10^{13}$, marginalizing over every unused suffix.
The common denominators including three pilot requests are
$10^{19}$ and $10^{29}$ in the two settings. Exact marginal totals
must equal the older published-in-repository counts for every
contrast. See [law builder](../scripts/batch_law.py).

### Computing very small nonempty probabilities

Collapse each possible marked vote count to its offer r and
truth bit. Let $N_r$ count offers with required size at most r.
In an outcome with any return, let j be the largest attainable
threshold for which $N_j\ge j$. The total number returned is
$N_j$. Any later threshold l must have $N_l<l$. Conversely these
conditions determine a unique winning threshold. This indexes
thresholds by the required size, even when several vote counts
map to the same threshold.

For the [integer recurrence](../scripts/batch_intervals.py),
first restrict the threshold list to sizes through 16. This
restriction is computational only and its discrepancy is bounded
below. For each possible winner j independently, keep the tuple
of cumulative counts at j and all larger retained thresholds.
A trial with offer r increments the suffix starting at the first
listed threshold at least r. Discard a state when a larger
retained threshold has already passed, since counts cannot
decrease. When there is no larger retained threshold, cap the
single count as described below. For each state store P, its
probability mass, G, the mass with no false offer eligible at j,
and F, the mass weighted by the number of false offers eligible
there. Start with $(1,1,0)$ at all zeros. A transition of mass
a with mass b for a false offer at or below j contributes

$$
 (aP,\ (a-b)G,\ aF+bP).
$$

Sum the incoming transitions before rounding. At the end keep
only $k=N_j\ge j$. Each final state contributes P to the
nonempty probability, $P-G$ to any error, $kP-F$ and F to the
two expected counts, and $F/k$ to the expected false fraction.
Sum over winners and states. Silence is one minus the nonempty
probability. This decomposition also handles the fixed thresholds.

### Error accounting

* For a discarded required size r, a change due to its omission
  requires $N_r\ge r$. Write $\mu_r=\mathbb E N_r$. By independence
  the expectation of the t-th falling factorial of $N_r$ is
  at most $\mu_r^t$. This follows by keeping only distinct-index
  terms in the power. Bound the probability by the minimum of
  $1$ and $\mu_r^t/(r(r-1)\cdots(r-t+1))$ over
  $1\le t\le\min(r,120)$. Use zero if r exceeds the roster.
  The ratios of successive bounds are nondecreasing so the
  loop may stop when the next cannot improve the bound.
* For the last retained threshold j, use the same bound with
  mean $\mu_j$ and a larger count cap h, choosing the first
  $h\ge j$ with probability bound at most $10^{-65}$. Discard
  states reaching h for that winner. Add all the probability
  bounds by a union bound to obtain B. Even if every omitted event
  changes its value completely, the absolute effect is at most B
  on a bounded share and MB on an expected count.
* At each state update round each of P, G, F **down** to a
  multiple of $1/U$, with $U=10^{90}$. No negative term enters
  the three recursions. If A cells are processed in total,
  the summed loss for P or G over kept states is at most $A/U$.
  Each missing unit of P can create at most M missing units of
  false-count moment through all subsequent trials. Summed F
  loss is therefore bounded by $(M+1)A/U$. The same bound
  suffices for the absolute error of $P-G$ and $kP-F$, since
  both subtracted quantities have one-sided losses. Division
  by k is exact rational arithmetic. Add this rounding bound to
  the corresponding truncation bound and round the two endpoints
  outward to 70 decimal places. Intersect with the deterministic
  range. A zero-width interval at zero certifies impossibility.
* The largest resulting width in any of the 24 method by population
  cells and six fields is below $4.26\times10^{-16}$. This is
  arithmetic precision conditional on the model, not sampling
  precision on unseen data. All values are stored as strings in
  [the interval file](../results/batch/intervals.json). The
  tests [exhaust small marked batches](../tests/test_batch_intervals.py)
  including skipped thresholds. For fixed cutoffs a separate
  floating-point Poisson-binomial recurrence agrees.

### Monte Carlo check

For each contrast, sample the number of simulated batches with
any potential offer, select that many batch indices without
replacement, then draw marks independently at those indices.
A subset of size k has probability $p^k(1-p)^{B-k}$ for B
simulated batches and per-case probability p. Thus under exact
sampling this is the independent Bernoulli law. The implementation
uses PCG64 and floating point. Every method sees the same outcomes.
[The archived estimates](../results/batch/study.json) include
sample standard deviations divided by $\sqrt{200000}$ for all
five measures. A standard error of zero does not prove that
the event is impossible. Hoeffding and a union bound give the
simultaneous 95% half-width
$\sqrt{\log(2\cdot72/0.05)/(2\cdot200000)}<0.00447$
for the 72 bounded proportions (silence, any error, false share
across six methods and four populations), assuming independent
batches. The interval recurrence avoids relying on this
approximation for rare events.

