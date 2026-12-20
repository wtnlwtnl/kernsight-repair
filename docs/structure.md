# Why two deadlines can explain a second rollback

This is a consequence of using **the same confirmation requests**
to judge different sets of timing requirements. We derived it after
the first Sakila comparisons and the original rule study. The
recorded measurements and decision procedures are unchanged. The
proof does not assume a particular data set, pilot, independence
between stages or additive edit effects.

## Question

Fix two reversible changes A and B. Consider **any** mapping from sets
of protected stages J to A, B or AB, with AB used on all stages D. The
mapping may even be an explicit table of size 2^d. Each stage can have
a distinct deadline. On n matched rows require k hits for every
recommended action, plus k separate valid misses by A and by B
wherever AB is recommended. The votes at all choices use the same
rows. Output vetoes can remove a recommendation. A hit is measured
at the hard corner of the numerical box. A miss requires failure at
the easy corner. The zero-radius case compares the same thresholds.
The job requirements remain throughout.

### A unique region

For k above n/2, the region where a single edit is recommended is
closed under removing deadlines. At each such J, some singleton has
k hits. Those hits persist if deadlines are removed. That singleton
cannot have k valid misses there. Instead of using both edits, any
passing mapping must use some singleton there. Conversely the pair
must be used when neither singleton has sufficient hits, provided
the required misses can be established. Thus **all passing mappings
agree about which J require two edits**, even when they return different
single edits. If neither side has enough evidence, a complete answer
can be impossible.

### The transition at two thirds

Suppose A serves two different maximal elements M and N of the
single-edit region. Their union strictly contains both and requires
the pair. On at least 2k−n of the same rows, A hits at both sets. The
job requirements are unchanged and hitting both means hitting the
union, so those rows cannot support a miss on the union. There are at
most 2(n−k) misses, including any effect of invalid rows. If **3k >
2n**, that is fewer than k. The mapping cannot pass.

It follows that there is at most one maximal set per singleton. With
two changes the single-edit region is therefore a union of at most two
families of subsets. This applies to the 10/13 and 12/16 designs. It
does not apply to 2/3 in the pilot or 11/20 in the assessment. With
distinct hit and miss cutoffs on the same rows the condition is
2k_hit + k_miss > 2n.

This threshold is sharp. For n/2 < k ≤ 2n/3, let A meet the first
deadline on k rows and the second on k rows with exactly 2k−n rows in
common. A meets the job goal on every row, B never does, and AB meets
both deadlines and the job goal throughout. A can serve either deadline
alone and the empty choice. A misses at least k times with both. One
implementation uses limits of 150 per stage, an installed time of 300
per stage and stage times of 20 or 180 under A. The two failing sets of
rows are disjoint, so a single A request never exceeds 200 in total.
Use 300 per stage for B and 20 per stage for AB. All outputs are valid.
The two maximal elements must both use A. Three rows with k=2 suffice.

### What a maintainer can ask

For **any** confirmed rule in this regime, every set J needing both
edits has a subset of size at most two still needing both. For each
maximal set pick one deadline in J outside it. Their union works. If
there is no maximal set, the job itself forces the pair. With two
maximal sets, one omitted stage can suffice if it is outside both.
Otherwise two together suffice. Two are necessary in Discovery 147.
These are conclusions within the tested pair, never about a different
change elsewhere or about the unique origin of a regression.

To simplify the action while retaining as many deadlines as possible,
remove J minus one of the maximal sets. Discard duplicate and strictly
larger removals. Every other sufficient removal contains one of those,
since the remaining set must be contained in a maximal set. The
remaining edit follows the fixed priority of the rule. The tool reports
all inclusion-minimal waivers and the number of equally small forcing
sets. Dropping a requirement is a decision for its owner. The software
never changes a requirement or deploys a patch.

In the three-input pilot itself the six labels need not reduce to two.
Even there, a forcing set of at most **four** exists. For each eligible
singleton, select a missed deadline from each of two inputs failing
its conjunction, counting a job miss as requiring no deadline. An
ineligible action needs none. For each singleton choose a different
missed deadline on each of its three inputs, with all six stages
different and the job always passing. Then forcing the pair requires
two deadlines per singleton. The six-label pilot is attainable, but
its complete mapping cannot be confirmed at 10/13 or 12/16.

## An empirical upper bound without searching over mappings

For a singleton T with valid outputs, all required checks and k hits
on the job alone, form P(T) from the individual deadlines on which T
also hits k times. This uses the same rows and the job on each hit.
P(T) need not have k **joint** hits. For 3k > 2n the following gives
an exact feasibility check.

1. Check the pair at D and ignore ineligible singletons. Retain the
   distinct maximal P(T) sets among the eligible singletons.
2. For each retained set require an eligible T that hits **the
   entire set** on k rows. Prefer the first eligible action with
   enough joint hits. Assign it to its subsets with fixed priority.
   Require that D still uses the pair.
3. Test both singleton misses on each minimal uncovered set. There
   are at most d single deadlines and d² pairs. With no labels only
   the empty choice needs checking. The pair must also pass its output
   checks and hit k times at D.

For necessity, take any maximal single-edit set M in a passing mapping
and its label T. Certainly M is contained in P(T). A stage in P(T)
outside M would lead to 2k−n hits at the union of M and that stage,
again contradicting the required misses. Hence M equals P(T).
If an eligible T labels no maximal set, there can be at most one
maximal set because only one other singleton exists. Existence of
the job hits forces at least one. Every stage in P(T) must be inside
that maximal set because its individual choice cannot use the pair.
The described list is therefore exact. Sufficiency follows by
monotonicity of the timing requirements and explicit joint checks.
The argument includes an empty maximal set, which differs from no
sets at all.

**The empirical upper bound cannot authorize a repair.** Searching
for the labels after seeing confirmation votes changes the statistical
experiment. We use the calculation to distinguish failures of proposal
selection from panels on which *no* assignment can pass those vote
requirements. Only the original pilot-selected rules are eligible
for actual confirmation and the per-trial error bound.

## Implementation and exploratory audit plan

The [explanation routine](../kernsight/explain.py) also works on arbitrary
pilot descriptions with up to six labels. For every stage store a bit
mask of labels that exclude that stage. Scan selected stages, tracking
for each union of masks the smallest number of stages needed, a witness
and the number of equally small choices. Only 64 states are needed.
Counting assignments instead of minimizing gives the exact number of
sets assigned to each edit. For each stage count the transitions which
would change the action when that stage is added. Every set at an
origin that changes must omit this stage, so it contributes exactly
once. These are counts over sets without a distribution over users.

We have seen complete decision outcomes, including some pilot labels,
from all but the new shared-site and preparation studies. On archived
matched trials count incompatible pilots, panels feasible at the
nominal level regardless of pilot labeling, and actual complete rules.
Use the original candidate, rows and checks in all calculations.
For every case with up to eight stages independently check the upper
bound by trying all allowed actions at each deadline set. For diagnostic
purposes report the minimum number of deadlines forcing two edits,
minimal waivers, and exact assignment counts among supported reports.
Do not combine experiments into independent projects or claim that a
data-dependent choice would retain the nominal error control.
