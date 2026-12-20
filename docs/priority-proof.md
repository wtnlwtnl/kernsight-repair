# One preferred radius and a range from the same 52 executions

The [procedure and amendment](priority.md) were written before the
comparison. Use the [serial conditions](serial.md) and
[range interpretation](order-range-proof.md). A priority is a
**question**, such as whether a required saving anywhere between
15% and 25% could change the answer when deadlines also vary by
0.05. The choice may depend on the pilot. Freeze exactly one
positive integer j ≤ 2,000 before taking any confirmation coin.

## Result

With the cutoffs in [Priority](../kernsight/priority.py), all the
following hold on a single release.

1. The probability of an early signal or any false reported timing
   assertion is at most **104019 / 2097152**. The original alarm
   and both original nominal conclusions are unchanged.
2. Every sample delivers at least the previous range.
3. If one could reach j with the additive fixed test defined below,
   this report reaches at least j, on the very same sample.

The last two statements compare reported widths, including on
samples where a report is false. They do not say that a larger
claim is more likely to replicate. The first statement counts
the union of errors of **one** procedure. It does not cover
repeating the trial after seeing an inconvenient result, the
behavior of untested inputs or the percent of issued reports that
are false. In particular a second analysis with j chosen after
seeing the first analysis can break it.

### Which fixed test?

Keep the nominal average and opposite decisions and their charge
as in [the comparator](../scripts/order_range_study.py), functions
`spare`, `enlarged`, `extra_cutoffs`. Where more than four columns
need 12 votes, charge the smaller of the four-column and elementary
bounds. Through t = 15 give this competitor a full 5% conditional
budget. Thereafter use the same late budgets as the range analysis.
Spend the difference on j at the lowest vote cutoff affordable at
the sharp single-column crossing price. This is `full_fixed` at
j = 500. It is a specific additive calibration. One can instead
give up the nominal conclusions or optimize a combined fixed test.
We make no dominance claim about such other procedures.

## Why sharing the rows matters

At an observed nominal pass let W be the previous reported radius.
For each request and face of the coin, let U be the conjunction of
all nominal votes, Z the conjunction at the two adverse corners of j.
Then Z implies U. Denote the number of observed Z successes by S
and the unobserved count at the same histories by T. If S reaches
the extra cutoff, return max(W, j). Otherwise keep W. This proves
property 2. The code checks the extra cutoff against the comparator
for each alarm time, each column regime and every possible priority.
It is never higher, giving property 3. Past 16 columns, all relevant
rules use one constant last regime.

### One edit

The worst case through t = 15 promotes a fifth point to 20 of 26
and keeps 1,995 points at 21. A priority already on the coarse
grid changes nothing. Later, keep the existing schedule. The
[sign-slice count](order-range-proof.md) yields

|t|Old numerator|New worst numerator|Denominator|
|---|---:|---:|---:|
|8–15|3,309,295|3,326,845|67,108,864|
|16–18|2,544,115|2,544,115|67,108,864|
|19–23|1,656,544|1,656,544|67,108,864|
|24|1,355,529|1,355,529|67,108,864|

### Two edits, grid cutoff 12

Keep the [joint game](order-range-proof.md) with average cutoff k,
opposite cutoff 13, and one visible row per fair reversal bit.
Add the two Z failure counts, one observed and one opposite. At
each node choose both vectors of nominal votes before drawing
the bit. On either face with a nominal failure Z must be zero.
A face passing all nominal tests allows either choice of Z.
A face with higher Z has higher joint endpoint. On equal Z, a
higher U determines the higher endpoint. When both are equal
and U is true the two nominal vectors coincide, so either tie
break gives the same sum of optimal continuation values.
Neither face earns a favorable nominal success if both U fail.

At a leaf, first require at least k observed successes in every
nominal column. Count one loss on the union of these events.

* A false nominal assertion, including the opposite assertion
  if all observed nominal votes succeeded.
* S ≥ 11 but S + T ≤ 13.
* At most one observed U failure and at least eleven observed
  higher faces with U true. Any false grid claim at 12 needs
  these conditions by the earlier disagreement argument.

The last event may include paths with no false expansion.
This is an **upper** count. Optimize the sum of the two child
values over the choices at each history. Removing a nominal
column which can no longer contribute an error is safe if
one keeps the recorded counters and lost unanimity flag.
Make every future vote of that column a success. This only
relaxes U, still permits the same Z outcomes and allows the
same favorable face. When the Z event becomes impossible,
ignore its remaining constraints and allow either orientation
on a U tie. The choice preserves an upper bound.

|Nominal k|Columns|Nominal only|With grid|With grid and j|
|---:|---:|---:|---:|---:|
|11|3|300|300|300|
|11|4|392|392|392|
|12|4|76|134|150|

All denominators are 8,192. For k = 12 partition the B columns
into groups of at most four. Pad the last with copies for the
bound. Charge 150 for the first group and 76 for each remaining
group. In the first game retain **global Z**, including obligations
in omitted groups. The permitted choices include this restriction.
A global favorable U success remains favorable in the smaller game.
Indeed the same orientation is possible when U becomes true on
an additional face, exactly as for a removed column. Thus a false
positive-radius assertion anywhere is charged in the first group.
If an omitted group is responsible for a false nominal assertion
the corresponding group game charges it. No independence of
groups or of the answers is required.

### Grid cutoff 13

A false unanimous grid claim requires thirteen favorable signs,
costing one leaf. Charge

* min(76 ceil(B/4), 15B + 64) for nominal k = 12, or 64 for k = 13,
* one for the grid, and
* 106, 15 or zero for the priority when it needs 11, 12 or 13
  votes, respectively. At 13 it is already covered by the grid.

Across all pair widths the largest charges by band are 392, 305,
171 and 155. Each divided by 8,192 is below the one-edit bound
in that band. Insert the latter in the first-alarm recursion
for every unchanged prefix length 0 to 24. The forward suffix
calculation and the backward optimization agree. The worst
case remains an unchanged release, establishing property 1.

## Two independent checks

The [certificate](../results/priority/proof.json) includes sign
slices, cutoffs and all early-or-false bounds. For the three small
games the [Python recursion](../kernsight/priority_game.py) reduces
the state. A separate [C++17 version](../scripts/priority_tree.cpp)
keeps every nominal column and both failure counts, uses all
labeled choices on both faces and evaluates the terminal inequalities
directly. The three counts agree after **1,126,365,563** choices of
potential vote pairs across memoized states. These are possible
actions of the recursion, not additional timing samples. A small
unpruned Python tree also checks short even and odd horizons. These
checks cannot verify the real experiment's assignment assumptions.

~~~sh
python scripts/priority_proof.py --out results/priority --verify
python -I -S scripts/priority_tree.py --out results/priority --verify
python -m pytest tests/test_priority.py tests/test_order_range.py
~~~

Only the optional second command needs a C++17 compiler.
[Image results and reassessment](priority-results.md) use the
same votes as the original report. No elapsed time is imputed.
