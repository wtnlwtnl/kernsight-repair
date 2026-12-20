# How much of a timing panel can be discarded?

A suite summary may keep counts for a job and each stage while
discarding the identity of individual runs. This question grew out
of [CppPerf](cppperf.md), which loses a different link between
measurements. We study three counters one could **choose** to keep.
We do not impute these counters to that dataset.

* Recover which sets of deadlines require the pair, given a trusted
  statement that some complete approval exists for that pair. For
  this we prove exact worst-case distances for three formats.
* Decide if a **specified** proposal passes, without that promise.
  Here we give a separate test, a sharp ambiguity interval and a
  bound on the number of joint counts we may need.

Both are retrospective questions about vote tables. Neither permits
a change to a preselected proposal after measurement, a claim about
a different workload or a bypass of functional checks.

## Part I. Forgetting a certified rule

Use the [same votes](locality.md) at one fixed radius, with $n$
matched rows per version. Require $h$ hard hits on the action
and $m$ easy misses on every proper nonempty subset, with

$$
r=h+m-n>0,\qquad \delta=2h+m-2n>0.
$$

An invalid row can neither hit nor miss. Assume at least one
complete mapping passes with AB at D. The region where AB is
required is unique even if some singleton choices are tied.
The mapping itself, its exceptions, guard bits and the identity
of the chosen singleton are **not** supplied. For each of A and B
always keep the valid hard job-hit total and one of these formats.

1. **Separate.** For each stage, count valid rows timely on that
   stage alone, regardless of job performance.
2. **Linked.** Count valid hard job hits also timely on that
   stage, for each stage separately.
3. **Pairs.** In addition to Linked, count valid hard job hits
   timely on both stages of each unordered pair.

All timely checks here use the hard corner. The counts do not
link A to B. No identities of requests are retained.

### Exact distances

Take the maximum absolute difference across corresponding
counters. Any two approved panels with different regions must
differ by at least the following amounts. The bounds are attainable
for four stages even with additive job clocks (the job sums its
stages), valid outputs and identical installed and AB times.
No assumption of additive *edits* is made.

|Format|Minimum separation|At 10 of 13|Tolerated error per count|
|---|---:|---:|---:|
|Separate|$\lceil\delta/2\rceil$|2|0|
|Linked|$\delta$|4|1|
|Pairs|$r$|7|3|

If every stored count is corrupted by at most an integer $e$,
exact recovery in the worst case is possible when $2e$ is less
than the distance. At equality or above, the two panels can give
identical corrupted values by rounding toward the midpoint.
Errors are in counts, not time or percentage points. No randomness,
privacy or cancellation assumption enters this statement.

### Proof and decoder

Make each corrupted count an interval by adding and subtracting
$e$ and intersecting with $[0,n]$. Equivalently use any honest
intervals of diameter less than the stated distance. Test whether
the upper end reaches $h$. A true count of at least $h$ always
passes. For Separate and Linked, keep the mask of passing stages
of each arm whose job count passes. A choice can use a single
edit if contained in some such mask.

* Each maximal single-edit set M has an assigned arm T. At most
  one such M can be assigned to the same T, since a union would
  have at least $2h-n>n-m$ hits and require m misses. All stages
  of M pass. For any i outside M, at least r rows hit M and
  miss on adding i. Those rows violate the easy limit on i.
  In either format the timely counter is at most
  $n-r=h-\delta$. The mask for T is therefore exact.
* With no maximal set both job counts are at most $n-m=h-r$.
  With one maximal set M there can be an unused arm. For each
  i outside M, the choice consisting of i alone requires AB.
  Thus the unused arm's Linked count for i is at most $n-m$.
  With Separate, the sum of its job and stage counts is at
  most $2n-m=2h-\delta$ by inclusion-exclusion. The respective
  interval widths exclude a spurious passing job and stage
  together. Such an arm contributes at most a subset of M.
* With Pairs, check all choices of size zero through two using
  the corresponding simultaneous count. Where AB is necessary
  both totals are at most $n-m$. Else one is at least h. A
  larger choice requires AB iff it contains a smaller choice
  requiring AB among these. Indeed, one stage outside each
  maximal set suffices, and there are at most two maximal sets.

For the distance claim, take an interval enclosing two purported
exact summaries in each coordinate. If all diameters were smaller
than the bound, the same decoder would recover both regions.

### Why none of the three distances can be increased

Use stages i, j, z, o with references 100 each and installed
times 300 each. AB restores the reference. Let timely mean 20,
late mean 160. These choices work at 500 bp, with saving over
25% and multiplier 1.45 at the hard corner, and multiplier 1.55
at the easy corner. In every construction o is timely, z late
for each single. With those values the job always hits unless
explicitly failed by setting z to 700. B always meets j and
fails i, and its job always hits.

**Linked and Pairs.** In the first table A meets i and j on
the same h rows, missing them on the rest. Only z forces AB.
In the second A meets i on the first h rows and j on the first
$n-m$ rows and the final $n-h$ rows. The latter groups are
disjoint. Now i and j together also force AB. A meets both on
exactly $n-m$ rows. The j count changes by $\delta$, the
joint i,j count by r. All other changes are no larger.
If $\delta\le0$ but $r>0$, use just r of the final $n-h$
rows for j. Then the Separate and Linked records coincide,
so even zero error is insufficient in general. The Pairs
bound still works if a force of size at most two is promised
inside every set requiring AB.

**Separate.** Initially A meets i and the job together on h
rows and neither elsewhere, with j always timely. In the
second table let its i and job counts be the ceiling and
floor of $(2n-m)/2$, respectively. Put these hits at opposite
ends of the table so their overlap is $n-m$. Thus i alone
now forces AB, and when neither i nor z is required B
still works. The largest count change is $\lceil\delta/2\rceil$.
The failed jobs do not alter the fact that z is late.

## Part II. Testing a proposal without the promise

Use a fixed mapping of the [published form](deadlines.md).
For $2h+m>2n$, reject a repeat of one arm on different maximal
labels. Check the output vetoes, the pair's hard hit at D and
each label's hard hit on the **entire label**. These are new
counters not generally provided by Part I. For misses use valid
rows only, separately per arm. If there is no label, test job
misses. If there is one label M, test every stage outside M
with the job. With two labels M and N check the same singleton
misses outside both. What remains are the crossing choices
$i\in X=M\setminus N$ and $j\in Y=N\setminus M$.

### Exact ambiguity from stage marginals

For A labeling M let $b$ count valid job misses at the easy
corner, and $f_i$ count valid misses with i protected. Let V
be the number of valid rows. Each $f_i$ is b plus the size
of a set $E_i$ of valid easy job hits failing i. A crossing
needs $f_{ij}=b+|E_i\cup E_j|$. Set
$u=\min_{i\in X} f_i$ and $v=\min_{j\in Y} f_j$. Then

$$
 \max(u,v) \le \min_{i\in X,j\in Y} f_{ij}
 \le \min(V,u+v-b).
$$

The extrema are sharp for arbitrary predicate tables given V, b,
the stage counts, and the **bit** saying the hard M hit count
passed. This is an abstract information bound. It ignores
restrictions from particular clock values. For the lower end nest
all sets from one end of the $V-b$ rows. For the upper end nest
X from the left and Y from the right. Other stages of M can
nest with X, others are unconstrained. All stages in M have
$f_i\le V-h$ by the hit assumption, so at least h hits at M are
possible with hard and easy predicates agreeing. Repeat separately
for B after swapping M and N. The two arms impose no ordering
constraint on each other's votes. The extremes hold simultaneously
over the two arms. If either upper end fails, reject. If both
lower ends pass, no crossing counts are needed. In between those
two decisions distinct tables with the same summaries can give
different verdicts.

### Using pair queries instead of row identifiers

Suppose an aggregator can return $f_{ij}$ for any distinct
stages on demand, including two in X. Assume exact counts. A
query gives
$E_i^\top E_j=f_i+f_j-b-f_{ij}$ using binary incidence columns.
For A the columns for X lie on at most $V-b-h$ rows because A
hits all of M on h rows. Build a basis from X. For each new
column query its products with the current basis. Its squared
length is $f_i-b$. Solve the basis Gram system. The residual
squared length is zero exactly when the column is in the span.
Otherwise append it to the basis. For each column of Y request
its products with only the final basis. All missing products
follow by linearity. Use exact rational arithmetic and recover
the minimum crossing count. With rank s this takes at most

$$
 s(|X|+|Y|)-s(s+1)/2,\qquad s\le\min(|X|,V-b-h).
$$

One can always use the smaller of the **a priori** bound
and direct enumeration. This bounds joint counter requests,
not arithmetic or execution time. It permits streaming rows
at the source, or querying a recorded panel there. It does not
make counts available in legacy datasets or allow independent
time series to be treated as matched.

### A matching order lower bound

For $h=m>2n/3$, $t=\min(\lfloor(n-m+2)/2\rfloor,
\lfloor d/3\rfloor)$ and $t\ge2$, consider d stages,
$t$ of type X and the rest Y. All outputs are valid, all
jobs hit, AB always hits, and B always meets Y and fails
X. For A use one separate failure row for each X stage. Each
Y stage fails on a common $m-2$ rows plus one of t additional
rows, all disjoint from the X failures. The rows fit within n,
and M=X hits at least h times. Every crossing for A has
exactly m misses. Fix t Y stages as examples, one for each
additional row. The remaining $d-2t$ Y stages are unknown.
Changing just one of them to use an X failure row makes one
crossing fail. It preserves stage counts, even exact M hits
and both full-set miss counts.

Consider any exact adaptive algorithm asking for arbitrary joint
counts of two stages. A query between two Y stages tells whether
their extra rows coincide. X versus Y tests equality with the
named X row. Maintain a partial assignment of the unknown Y
stages to t colors. Return inequality whenever an as yet uncolored
Y is involved. As soon as such a vertex has been queried against
$t-1$ distinct other stages give it a color different from all
previously queried colored neighbors. This is possible as at most
$t-1$ colors are excluded. Already colored endpoints get the
actual answer. At any stop this extends greedily to a consistent
passing table. If fewer than $(t-1)(d-2t)/2$ queries have been
asked, some unknown Y is still uncolored. Giving it an unqueried
X row instead agrees with every answer while breaking approval.
This proves an order bound of $\Omega(d\min(n-h,d))$ in this
regime. It concerns a pair-count interface, not arbitrary database
queries or access to the original bit masks.

## Checks fixed before computing the new results

The earlier [choice](questions.md) and [stage](locality.md)
audits are known. No summary corruption, aggregate acceptance or
rank calculations have been run on those records. This is a
retrospective check. The new controlled [SQL study](balance-sql.md)
is in progress. Its enrollment, measurements and primary analysis
will not be changed. Use it as a separate holdout on the two
counter questions. Report the following even if no gains occur.

1. For Part I keep every complete pair, including those without
   assessment support. Check at zero, at five points when covered,
   and at each exact endpoint. Repeat only on later measurements
   still supporting that choice. On later majorities the first
   two formats have no general guarantee. The last has the
   shape promise inherited from the same confirmed mapping.
   Record failures with exact counts. Also report how many regions
   the upper-end decoder recovers for **all** errors up to 1, 2
   and 3 counts per coordinate. Determine the first failing error
   exactly. Testing every minimal force suffices. For one arm the
   required increase is the largest positive shortfall from h on
   the needed counters, or zero. Minimize over arms and forces.
   The first error is the ceiling of half this value (zero for
   an already wrong region). Independently compare all deadline
   sets using the original clocks. Never interpret robustness of
   this decoder as a maximal decoding radius of the instance.
2. For Part II test all proposed pairs at zero, including failed
   proposals. Compare with the existing complete vote decision.
   Report initial failures, cases resolved by margins, ambiguous
   proposals requiring joint information, and all disagreements.
   Check the exact rank procedure against enumeration on all
   cases reaching the crossing step, even if unneeded. Use the
   same hard and easy corners on approved cases at five points
   and the endpoint. Run the same procedure separately on the
   paired SQL wall and thread panels. Count no new alarms.
3. Exercise constructions for all small cutoffs and with unequal
   thresholds. Include invalid outputs and empty masks. Compare
   Gram and direct counts on wide constructed panels with exact
   ranks, varying width, threshold, failure and status. Record
   counters read and arithmetic time separately. The narrow real
   studies are not evidence of scalability. This experiment makes
   no timing or alarm claim outside the previously approved rules.

### Constructed width check

Use $d=16,64,256,1024$ with equally many deadlines in X and Y.
Take $(n,h=m)$ equal to (13,10), (26,19) and (52,36).
Use the lower-bound construction above, now repeating the X
patterns to fill half the stages and assigning Y to the t
colors cyclically. Compare the passing case with changing the
last Y to the first X row. The rank is t. There are no job
misses. This design has many repeated column patterns. The
basis implementation still requests all its basis products
but performs the arithmetic only on distinct profiles.
At the same dimensions add less regular columns. Keep the
first t independent X directions, then use random nonempty
subsets of these rows. For each Y choose exactly m−1 failures
disjoint from the t rows or, for the last failing Y, replace
one by the first X row. Use seed 818074. Give both procedures
the same in-memory union-count function, using a bitset per
stage. This is a query-interface comparison. A client with the
bitsets themselves could work on them directly.

Check the exact minimum each time, not just a Boolean. Compare
counter calls and thread CPU time on one logical CPU, excluding
construction. Take one untimed verification then five timed
repetitions in alternating order. Use medians, reporting the
assumed incremental cost per pair query that would balance a
slower procedure with fewer requests. This last linear cost
model excludes concurrency and batching.
