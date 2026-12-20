# What if the machine remembers every earlier measurement?

## Target and assumptions

The [ordinary confirmation](deadlines.md) targets probabilities
on new requests under a sampling model. The [parity bound](carryover.md)
allows one form of short memory. This study changes the target to
local comparisons under random assignment, allowing arbitrarily
long dependence on **past** orders. No conclusion covers future
traffic, a run starting from a different state or reversing a
whole sequence of assignments.

Freeze a plan, including a complete mapping of deadline sets,
before confirmation. On each of n fresh requests specify a pair
of running orders. Measure one using a fresh, independent fair
bit. Keep the full schedule, even if the outcome seems settled.
Treat both potential votes on this request as fixed before the bit.
This is a randomization model. The response table may depend on
any earlier bits and observations, including accumulated cache
effects. Independent outside noise can be included in that table.
Future bits cannot affect it or be anticipated. A hidden process
choosing outputs after learning the current bit, beyond the choice
of execution order represented by the potentials, violates this
model.

This use of the actual past and two possible current assignments
follows [Bojinov and Shephard, JASA 2019, Section 3](https://doi.org/10.1080/01621459.2018.1527225)
and [Ham et al., Management Science, Section 2](https://doi.org/10.1287/mnsc.2024.08235).
See the corresponding [time series experiment](https://arxiv.org/abs/1706.07840)
and [design-based confidence sequence](https://arxiv.org/abs/2210.08639)
manuscripts. They study causal effect contrasts. We ask which
**binary majorities** a finite ordered benchmark can support
about a repair. The sample size is fixed. Our tests cannot be
stopped when a favorable estimate first appears.

For each condition j write X for the chosen vote and Y for the
unobserved vote from the other order **at that same history**.
Use column sums over the n histories actually reached. A complete
report requires every column to meet its target.

1. **Order average** means sum(X + Y) > n per column.
2. **Opposite** additionally means sum(Y) > floor(n/2) per column.

The second answers a question about flipping the current order,
one history at a time. At the moment of reporting we already
require sum(X) > n/2. A majority in Y then implies the first
claim too. Both are statements about separate column totals.
They do not imply a majority of successful conjunctions.

The columns come from [the same frozen mapping](../kernsight/order_rule.py).
One column requires a hit of the nominated change at all deadlines.
Each maximal exception requires a hit of its assigned singleton.
For each singleton in a pair, require a valid miss at each minimal
set outside the exceptions. These statements are sufficient by
monotonicity at each history and in both orders. Invalid output
earns no hit or miss. The ordinary observed output and boundary
checks still veto a proposed edit. We give no universal guarantee
of functional equivalence. The calculation concerns the initial
numerical limits only.

The risk is the probability over the order bits of making **any
false statement in a single frozen report**, conditional on the
pilot. The target can vary with the path through the assignment
tree. Selecting the worst column after seeing the path prevents
simply applying an ordinary fixed-witness argument. Reports on
alternative policies in the study are separate comparisons. There
is no guarantee simultaneously across releases or policies or
conditional on issuance.

## Exact tail for one column

Let S and T be the totals of X and Y and let k be the observed
cutoff. On a request with different potential votes, X−Y is
an independent fair sign given the past. Concordant requests
add zero. Read only the signs at disagreements, extending with
unused independent signs if the process runs out. Let H(t,d)
be the probability that a simple fair random walk hits d>0 by
time t. Reflection at the first visit gives

    H(t,d) = Pr(2 Bin(t,1/2) − t >= d) + Pr(2 Bin(t,1/2) − t > d).

* **Order average.** If S≥k and S+T≤n then S−T≥2k−n. At
  most n active signs are available. The sharp risk is
  H(n,2k−n). For attainment, use discordant potentials up to
  first passage at i. Set both votes to one on (n−i)/2 further
  requests and to zero otherwise. The parity is guaranteed by
  the barrier. On crossing paths S=k and S+T=n.
* **Opposite.** Put u=floor(n/2) and d=k−u. On S≥k and T≤u
  the walk must reach d. If it first does so after i active
  signs, at most (i+d)/2 + n−i observed votes can be one.
  Thus i≤2n−k−u. The sharp risk is H(2n−k−u,d). For
  attainment use active signs until the first passage by
  this time. Give both votes one on k−(i+d)/2 remaining
  requests and zero elsewhere. The number is nonnegative
  since 2n−k−u≤k+u for k>n/2. There are enough slots and
  T=u. A later passage cannot attain the event.

These sharpness arguments use an unrestricted binary response
tree. They do not claim a particular processor implements a
worst-case strategy. For n=13 and k=10 the first bound is
470/8192, exceeding 5%. For n=26 and k=18 it is 3,505,699
out of 67,108,864, also exceeding 5%. An independent model
can be misleading even for a single condition.

## Multiple columns with a common assignment

A direct union bound uses B times the single probability.
At k=n an improvement holds for any number of columns.
Every visible vote must be one. For a false claim there must
be at least d active requests, counting a request once if
**any** column disagrees between orders. Here d=n for an
average claim, d=n−floor(n/2) for an opposite claim. At each
of the first d such requests, at most one fair sign keeps
every visible vote one. Success probability is at most
2 to the power −d by conditioning successively. Copying a
single extremal column shows sharpness.

We can do better than adding the separate error bounds when
the rule contains few conditions. Require k for an order
average and m≥k for an opposite majority. At a node represent
each column by two integers

    a = n − k − observed failures so far
    b = n − failures so far in the two potential orders combined.

At the root there are B identical pairs (n−k,n). The four
possible pairs of potential votes give the following children.

| Potential votes, heads then tails | Heads state | Tails state |
|---|---|---|
|1, 1|(a,b)|(a,b)|
|0, 0|(a−1,b−2)|(a−1,b−2)|
|1, 0|(a,b−1)|(a−1,b−1)|
|0, 1|(a−1,b−1)|(a,b−1)|

With r bits left, maximize the sum of the two child counts
over these choices in all columns. There is only **one**
heads branch and one tails branch. The adversary sees the
history and may choose a different maximizing strategy at
each child. Backward induction therefore gives the exact
number of bad leaves of the unrestricted binary game. Divide
by 2^n. Real inclusion relations among votes might lower the
risk further. We do not claim sharpness for every job.

A negative a in any column kills both reports. The stronger
report is unavailable forever once any a falls below m−k.
For a possible strong report the remaining number of
opposite failures needed in a particular column is

    h = b − floor(n/2) + (n−k) − a.

At a leaf count a bad path if some b≤0 or, for an attainable
strong report, some h≤0. To shorten the calculation use
three rules.

* The adversary can guarantee a bad leaf if
  b≤2 min(a,r), or h≤min(a−(m−k),r) while the stronger
  report remains attainable. Choose concordant failures in
  that column as needed, then make all observations hits.
* Drop a column with b>r+min(a,r) and with either h>r
  or the stronger report already unavailable. Even taking
  every possible failure cannot falsify that column. Making
  the remaining votes of that column all hits can only
  help the adversary. Keep the flag for earlier lost strong
  eligibility.
* Permute identical columns and exchange the two coin
  faces simultaneously in every column. Neither operation
  changes the maximum. The tests also use an uncompressed
  enumeration without these reductions on small trees.

## Fixed thresholds for three stages

With one edit there is one column. A pair gives B from 3
through 10, since the maximal sets and minimal excluded sets
are each antichains of at most three members here.

|n|B|k|m|Joint risk numerator|Denominator|Calculation|
|---:|---:|---:|---:|---:|---:|---|
|26|1|19|22|2,535,095|67,108,864|Exact tree|
|13|3|11|13|300|8,192|Exact tree|
|13|4|11|13|392|8,192|Exact tree|
|13|5–10|12|13|15B + 64|8,192|Union for average plus shared unanimity|

Every row is below 0.05. With B=4 and k=11 even the union
over average claims alone gives 424/8192. Adding the two
single-column bounds for n=26 gives about 0.050041. Exact
tree evaluation avoids losing a vote at either boundary.

The [recount](../scripts/order_bounds.py) also constructs the
maximum error for smaller cutoffs. With five columns, k=11
admits 481 bad average leaves in 8,192. With two columns an
opposite cutoff of 12 admits 576. For a singleton at n=26
an opposite cutoff of 21 admits 4,265,984 in 67,108,864.
Copying a column preserves an adversarial example. Together
with the one-column examples above, this rules out either
smaller coordinate in the stated table for the unrestricted
game at these sample sizes.

~~~sh
python scripts/order_bounds.py --out results/order-game --verify
python -m pytest tests/test_order_game.py tests/test_order_rule.py
~~~

