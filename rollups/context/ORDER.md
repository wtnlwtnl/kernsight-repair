# How much does reading the largest summary first buy?

21 December 2026 UTC, after seeing all results in [the main stopping
analysis](GAIN.md), including 85 against the minimum of 84 for deciding
whether the gain G is positive. We have an expectation over random order
for finding the union. We do not yet have it for deciding the sign or
exact value of G. This exploratory check concerns how to interpret
near-equality with an optimum on a particular sample.

## Keep the same information

Use the two reported counts as upper bounds. Unknown rows remain
unrestricted. For each decision and event, condition on the actual table.
Give every eligible next detail equal probability. Skip rows which can
neither add a key nor beat the current largest match. The skipped rows
stay irrelevant as the covered set grows and the largest row increases.
Compare with descending totals, the remaining-capacity order and the
minimum under hindsight on the same inputs. Keep the original window
and subsequent week separate. Include panels resolved immediately.

We will compute the exact distribution of detail counts, with arithmetic
on rational probabilities. Contrast the expected cost with descending
totals and the probability of equaling the minimum. Report how many
events have any room to improve under this skip rule and, separately,
how many are insensitive to ordering. Repeat with uniformly random
tie resolution inside the largest displayed total. This second comparison
can distinguish the influence of the path tie-breaker. Do not interpret
random ordering as a model of developer behavior. Use exhaustive
permutations on small examples as an independent check.

## Why a small gap may not generalize

The following applies under the stated upper-bound model. It is a
special case of comparing the cost of learning an answer with the
fewest observations that certify it on a realized input. See the
[overview of certificate complexity](https://doi.org/10.1016/S0304-3975(01)00144-X),
[query-competitive sorting](https://doi.org/10.1016/j.tcs.2021.03.021) and
[set selection with uncertainty](https://doi.org/10.1007/978-3-031-32726-1_23).
Those problems have different inputs and objectives. Here all costs count
detail views, and we assume the summaries are already available. We make
no claim of a new general result about query complexity.

Let n be at least two and count rows that could cover something before
any observation. Require a correct answer on every permitted input.
For inputs on which some detail is necessary, let k be the minimum
size of a sufficient set of details on the true input. More observations
cannot invalidate sufficiency.

* A fixed deterministic rule can need all n views when one would suffice.
  Let the target be two keys a and b of one category. Every summary
  allows two keys. All rows show only a except one, which shows both.
  A deterministic reader seeing a each time has some last row. Place
  the exceptional row there. Until opening it, the reader cannot
  distinguish the completion in which this row shows only b (positive
  gain), only a (smaller union) or both (zero gain, full union). One
  full row by itself certifies all three answers. This meets the trivial
  upper bound n on cost divided by k.
* A uniform permutation has expected cost at most k(n+1)/(k+1).
  Fix one minimum sufficient set. Stop no later than its last position.
  The k positions cut the remaining n-k slots into k+1 exchangeable
  gaps, each of expected size (n-k)/(k+1). Skipping permanently
  irrelevant queries cannot increase cost. Thus the ratio of expected
  cost to k is at most (n+1)/2. For a matching lower bound, average
  over the n possible positions of the exceptional row above. For any
  fixed random choices the path of all-a answers visits it on average
  at (n+1)/2. Some fixed input therefore costs at least this much in
  expectation for the randomized reader. No stochastic model of the
  measurements is needed.
* For deciding G>0 on a panel with positive gain, k is at least two.
  Any single observation is compatible with all other rows being
  empty. The uniform-order bound on the ratio improves to (n+1)/3.
  This too is tight. Let the two keys occur once each in two separate
  rows, the others empty, with every summary allowing one key. A
  reader needs both nonempty rows. Place these two rows uniformly
  without replacement. After each observation the remaining positions
  are still exchangeable. The expected second position is 2(n+1)/3,
  against a minimum of two. This is an evaluation on positive inputs
  of a reader that must still be correct on every input.

The constructions allow slack between a summary count and its matches
to a restricted target set. A rule that can see identities or additional
constraints on unread rows would pose a different problem.
## Observations

Run `python -S src/detail_order.py` after `src/gain_bounds.py`. The
[distribution](../results/order_distribution.csv) retains integer
numerators and denominators. For each subset of opened rows, evaluate
the sharp bounds on the actual responses received so far. At a stopping
state put unit mass on its cardinality. Otherwise average the child
distributions over every permissible next row, one child for each
choice. The result depends on the revealed subset, so each subset
need be evaluated only once per policy and decision. A random ordering
induces the same law. Eligibility can disappear and cannot return.
The test suite checks against all permutations of small examples and
the exact distributions for both hard families above.

| Decision | Rollups | Minimum | Uniform, expected | Highest count with random ties, expected | Highest count with path ties | Remaining capacity |
|---|---:|---:|---:|---:|---:|---:|
| Any gain, original | 73 | 84 | 134.43 | 87.33 | 85 | 87 |
| Exact gain, original | 73 | 148 | 169.22 | 152.00 | 152 | 150 |
| Any gain, later | 6 | 3 | 5.33 | 3 | 3 | 3 |
| Exact gain, later | 6 | 3 | 5.33 | 3 | 3 | 3 |

For the first row of this table, 29 decisions need no detail and 17 more
have the same cost in every order after skipping exhausted rows. Cost
varies in the other 27, including 20 of 31 with positive gain. Descending
total with path ties reaches the minimum on 26 of those 27. Within
descending total only four panels vary across tie orders. The [observed
case costs](../results/order_costs.csv) show why an average near the
minimum does not imply that the next largest summary always contributes.

In [#167019](https://github.com/rust-lang/rust/pull/167019), the detail
with total 56 matches 22 of 28 targets. The next largest reports six
increases, all outside the target. The one reporting two increases
matches two new targets. Reading it second would have settled that the
gain is positive one inspection earlier. A fourth positive row is still
needed to decide whether the gain equals two or three. This is the only
event contributing to the difference between 85 and 84.
