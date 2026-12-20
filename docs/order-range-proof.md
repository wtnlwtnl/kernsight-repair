# An order statistic can select its own error

## What is fixed, and what is selected?

The candidate edits, the rule mapping deadlines to edits, the grid,
the comparison templates (chosen before each independent coin), and the
sample size are as in [the design](order-range.md). We keep both
[original order conclusions](order-game.md) at zero. This calculation
adds a selectable radius. Each row is evaluated at a history actually
reached, under its two possible current orders. Dependence on the
entire past is permitted. The coin must be hidden while both potential
responses are specified. No stopping at a favorable result.

For each potential order a row gets a single score. This is the largest
integer radius for which all hits at the harder corner and all valid
misses at the easier corner hold together. Give a failed row –1.
Monotonicity makes this a prefix of the ordered radii. A positive
answer at radius j asserts a strict majority of the **2n joint votes**
at j. A row passing all conditions at j also passes at each smaller
radius, including all intermediate real targets in the box.
This assertion implies the separate majorities but the converse is
false. The opposite-order assertion remains at zero only.

The [iid argument](deadlines.md) uses a first false level fixed
conditional on the pilot. With adaptive histories the first false level
can change along the branches of the experiment. Earlier work uses
adaptive threshold splits in the context of
[robust sampling, Section 1](https://arxiv.org/abs/1906.11327)
and [online learning, Section 13](https://arxiv.org/abs/2101.09054).
The time-uniform quantile results of
[Howard and Ramdas](https://arxiv.org/abs/1906.09712) concern a
different experiment with iid observations. We use a finite count for
a paired choice with an unobserved alternative at each realized past.
What matters here is the number of *visible* hits needed for a claim
about both orders.

## One column and many radii

Orient the coin at each node toward the larger of the two scores.
Break a tie before the draw. Write h for the total number of times
this higher face was observed. It is hidden. Along the binary tree
there are exactly binom(n,h) paths with this count. The change of
coordinates is a bijection, including on a fully adaptive tree.

For a fixed radius with visible cutoff k > n/2, let S,T count
visible and opposite successes. A false assertion needs S ≥ k
and S + T ≤ n, hence S − T ≥ d = 2k − n. The difference changes
by +1 or −1 on a disagreement and stays fixed on a tie.
With h higher faces there are at most

    min{binom(n,h), binom(n,h-d)}

such paths. Take coefficients outside the range as zero. To
see the second bound, flip the orientation signs at disagreements
through first passage to d. This decreases the higher-face count
by d. Decode by replaying the tree, using the already recovered
history to identify the next disagreement. Flip there until the
recovered walk first reaches d. Copy all remaining signs. Thus
the mapping is injective even when the disagreement positions
depend on the past. One must replay on the decoded history, since
the encoded history need not have the same disagreements.

For a menu assigning cutoff k to M(k) different tested radii,
the count of paths with **any** false report is therefore bounded by

    sum over h of min{ binom(n,h),
                       sum over k of M(k) binom(n,h+n-2k) }.

Divide by 2^n. This first adds over radii *within* a sign count.
For a single radius it agrees with the reflection probability
H(n,2k−n) in the [order calculation](order-game.md). If that
fixed k is accompanied by any number of additional radii priced
at K with 2K−n ≥ k, the one-column bound does not increase.
Indeed, all additional terms are zero for h < k. For h ≥ k the
first term has already reached the cap. This observation alone
does not cover several columns or a simultaneous opposite claim.

## Sharpness for a sufficiently fine grid

With one cutoff k, any false report requires h ≥ d. This upper
tail is sharp if and only if at least binom(n,d) radii are
available in the unrestricted paired score model.

Necessity follows from the h = d term above. For sufficiency keep
an interval of radii and three remaining counts, initially

* d = 2k−n favorable disagreements,
* a = n−k concordant successes,
* b = n−k concordant failures.

With r = d+a+b rows left the interval has binom(r,d) positions.
Split it into binom(r−1,d−1) positions for a favorable draw and
binom(r−1,d) for an unfavorable one. When a > 0, put the unfavorable
part on the left and set the smaller score at its right end, the
larger at the end of the entire interval. A favorable draw narrows
the interval to the right part where the higher score alone passes.
An unfavorable draw keeps the left part where both pass. When
a = 0 put the unfavorable part on the right. Place the lower score
just before the whole interval and the higher score at the end
of the left part. An unfavorable draw now keeps only radii at
which both fail. Decrement the count for the realized outcome.

If d reaches zero, fill with the remaining concordant outcomes.
If the selected subinterval is empty, success is impossible.
The two endpoints are determined **before** the next bit.
Every path with at least the initial d higher faces produces a
radius with S = k and S + T = n. Reporting the largest radius
passing the visible test cannot restore the missing majority.
Thus the upper tail is attained. This construction specifies a
possible response law. It does not estimate the frequency of
this effect on any physical machine.

### Integer times for a counterexample

Use n = 13 and k = 11. Fix an action with two edits, no exceptions,
two stages, each with reference 5,000, and valid outputs everywhere.
The installed stages take 5,000 each. Either singleton takes
10,000 per stage, hence always misses. A potential default with
score e takes 4,000 and 3,999 − e. At the hard corner of radius
j its saving check is

    7,999 − e < 8,000 − j

and its absolute deadlines always hold. The possible scores −1
through 714 are realizable with positive integer times. There
are 715 radii including zero, fewer than the available 2,001.
On all 8,192 reversal paths the calculation gives

|Test|Bad paths|Probability|
|---|---:|---:|
|One fixed hit condition, sharp upper bound|106|1.294%|
|Select the radius with the same cutoff, attained|1,093|13.342%|

For the first row the other two conditions are identically true.
For the second row the selected radius can be zero. All paths
counted as bad are still bad when the full grid is available.

## Protecting the original and the expanded claims together

### Singleton

At nominal limits order the possible votes as (1,1), (1,0) or
(0,0), higher score first. For a fixed count h, start with zero
visible and opposite hits. At a node with r remaining rows and
h remaining higher faces, maximize the sum of the next two counts
over the three choices. The higher branch consumes one higher
face and adds the pair to (S,T). The lower branch keeps h and
adds the reversed pair. Infeasible counts contribute zero.
At a leaf count

    (S ≥ 19 and S+T ≤ 26) or (S ≥ l and T ≤ 13).

Call this upper count A(h). Allowing the adversary to know the
total h can only increase its power. Add A(h) inside the minimum
in the menu bound, along with the counts for positive radii.
In all three nominal schedules the sum of the A(h) already
matches the exact unrestricted nominal count.

|Matched first alarm t|Opposite l|Original|Including positive radii|Denominator|
|---|---:|---:|---:|---:|
|8–15|22|2,535,095|3,309,295|67,108,864|
|16–18|22|2,535,095|2,544,115|67,108,864|
|19–23|23|1,647,524|1,656,544|67,108,864|
|24|24|1,346,509|1,355,529|67,108,864|

Through t = 15 charge 20 votes for the four multiples of 500
basis points and 21 elsewhere. Later charge 21 votes for the
20 multiples of 100 and 22 elsewhere. This exploits rounding
on one fixed menu. The best approved coarse endpoint and fine
endpoint are sufficient to find the largest approved radius.

### Pair

Use the [nominal tree](order-game.md) with 13 rows and B
conditions. At a positive radius ask for K common votes.
Write U for the AND of all required votes at zero, separately
in each possible orientation. A false expansion implies

1. at least K observed U successes, and
2. at least 2K−13 rows where the higher joint score was
   observed and U succeeded.

The second follows by counting disagreements at the selected
radius. The positive disagreements alone number at least
2K−13 and each has U = 1. These two conditions need not
suffice for a false expansion. It is safe to charge them.

Keep the nominal state of each column, plus g = 13−K remaining
permitted failures of U and e = 2(13−K) remaining permitted
failures of the second event's row predicate. On a given side
of a coin decrease g when U fails. If neither side passes U
decrease e on both. If just one passes, only it can have the
higher joint score. If both pass, allow either to be higher.
In this last case all nominal states coincide between the
children, so either choice gives the same sum.

At a leaf add the event g,e ≥ 0 to the nominal error by logical
OR. If any column can no longer reach k, no extension can
qualify since K ≥ k. If g or e is negative drop the extension.
If e is at least the remaining horizon and g ≥ 0 the adversary
can make every future U equal to one and guarantee the charged
event. When removing columns that cannot become false, retain
all previous g,e decrements and the flag for a lost opposite
claim. Filling a removed column with future ones cannot lower
the adversarial count. It relaxes U on each face, and, if it
creates a tie, the previous preferred face remains possible.
If no nominal errors are still possible, the binomial count
of at most e lower faces among the remaining draws suffices.

|k|B|Original bad leaves|Including K = 12, upper count|
|---:|---:|---:|---:|
|11|3|300|300|
|11|4|392|392|
|12|4|76|134|

The denominator is 8,192. The first two upper counts match
the nominal optima in the enlarged binary model. No optimality
is claimed for an individual job. We compare this recursion
to complete, unreduced small trees in the tests.

At k = 12 group up to four columns at a time as before,
padding with copies. To use K = 12 charge the **first**
group 134 and subsequent groups 76. Every nominal error is
an error on at least one group. An expansion error satisfies
the two necessary conditions **on the first group**, even
when a different column was false. Indeed removing other
columns can only increase both nominal U values. One can
keep the original favorable face if both group votes become
one. If neither original vote passed, no favorable credit
has been lost. This is a relaxation of the event, not a
claim that the first group alone has false timing conclusions.
No independence across groups is assumed.

For K = 13 the extra claim alone costs at most one leaf
since all 13 orientations would have to be favorable. At k = 13
the original average and opposite together already cost at
most 64 leaves for any width. With k = 12 and K = 13 use
76 leaves per group plus one. These bounds fit the singleton
prices at each t for all widths specified in the schedule.

### Coupling to detection

Apply the exact prefix accounting and independent backward check
of the [serial calculation](serial.md) using the four larger
singleton prices. Both agree at all 25 unchanged lengths.
The maximum is **104019/2097152**, still at 24 unchanged rows.
The largest value before 24 is about 0.049312. In the first
order trial there is no paired monitoring guarantee. Use only
the first price, conditional on reaching confirmation.

All comparisons keep a single nomination per pilot and the
original observed checks and vetoes. The error probability is
over a complete procedure before conditioning on a report
being made. A posterior error fraction among published reports,
a guarantee of software equivalence, and a prediction about a
new request are outside this calculation.

## Reproduction

~~~sh
python scripts/order_range_proof.py --out results/order-range --verify
python -m pytest tests/test_order_range.py tests/test_range_game.py
~~~

The [certificate](../results/order-range/proof.json) contains the
counts by sign total, the width checks, all conditional envelopes
and all 25 joint bounds. The [range test](../kernsight/order_range.py)
needs only sorted observed scores. The large trees in
[the supporting calculations](../kernsight/range_game.py) are
needed to derive the scheme, never at decision time.
### Independent check of every pair computation

The optional [C++17 enumeration](../scripts/order_tree_check.cpp)
uses both observed and opposite failure counts in every column.
It retains all columns until the horizon, including ones that
can never become false. For each state through row 12 it tries
every pair of labeled failure vectors, including assignments
that differ by exchanging the faces. At the leaves it evaluates
the inequalities directly. It memoizes permutations of the same
state, merges counters above the extension's budget, and rejects
a branch when even the nominal visible threshold has become
impossible. It shares no code with either Python recursion.

The three deployed games have 1,043,162 distinct states and
177,506,624 vector pairs evaluated in total. The six final counts
match the table exactly. This checks the counting implementation.
The reduction from false extensions to a necessary terminal
condition still requires the argument above. A standard-library
Python driver with a C++17 compiler can repeat this check without
any package install or access to the experiments.

~~~sh
python -I -S scripts/order_tree_check.py --out results/order-range --verify
~~~
