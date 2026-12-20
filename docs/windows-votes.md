# How harmful is taking consecutive measurements?

## Prescribed after seeing one trace

This is a **secondary check** of the [redraw analysis](redraw.md)
and [partition diagnostic](split-audit.md). We have seen those
results and plotted the anomalous native job 27. A rollback of
the middle stage there had 98 votes in 200 assessment rows with
only 17 changes of status in that order. We know the usual vote
counts on the other assessment tables. We have not counted their
runs or measured the window effects below. Nothing in this check
reclassifies the original results. The separate randomized
[interleaving trial](interleaving.md) keeps its existing design.

Use only the 65 image proposals (Rule, complete nominal level)
and the eight schedules on all 579 retained Sakila actions (each
at its original stated level). Keep all standing checks. Reapply
the 13/10 and 26/18 cutoffs to complete matched rows, including
behavior vetoes. The population is the fixed **assessment** table
for that proposed rule or period. A stationary machine or random
ordering of the vote sequence is not assumed. No test is rerun.

* Compare a uniform n-subset of N rows with the n consecutive
  rows starting at a uniform position in 0 through N−n. Also
  compute a circular window with N possible starts. The latter
  permits a splice between last and first so that every row
  has the same inclusion probability. Neither simulates new CPU
  time. For Sakila a request position is an input index shared
  by all bindings. In particular a dedicated period ran all
  inputs on one binding before the next binding. Such an index
  window does not represent simultaneous wall-clock time.
* For each design report expected passes with and without support
  on the whole table. Separate absent timing majorities from
  vetoes. Count how many panels lack a timing majority but have
  a short-window pass probability above 5%. The finite-population
  calculation for a uniform subset is a reference, not a guarantee
  for consecutive windows.
* To diagnose temporal clustering, for each panel take the vote
  condition with the **fewest** votes, breaking ties by recorded
  column order. For images use the sorted action, deadline mask,
  then hit indicator of the original redraw implementation. For
  Sakila use the declared descending submask order. This choice
  does not depend on row order. Test too few runs conditional on
  the number of votes, under the hypothetical model of uniformly
  permuted rows within that panel. Use the exact one-sided tail,
  and 1 for constant columns. Holm correction at 5% across
  65 + 8 × 579 = 4,697 panels. Include all eight periods and
  the inspected example. Report it separately. This diagnostic
  was chosen after seeing the example. It is not a new randomized
  test or a statement that the cause of any clustering is known.
* Verify all run distributions on small instances against literal
  binary sequence enumeration and on the encountered population
  sizes against the number of possible subsets. Check each count
  on the full panel and ensure that the uniformly sampled
  comparator recovers the earlier exact subset count.

## Results

A run is a maximal consecutive sequence of identical votes. With
a positive a votes and b nonvotes, a uniform permutation has
C(a+b,a) possible binary strings. Those with 2j runs choose j
positive parts of a and j of b, in either alternating order.
There are 2 C(a−1,j−1) C(b−1,j−1) choices. For 2j+1 runs add
C(a−1,j) C(b−1,j−1) and C(a−1,j−1) C(b−1,j). Sum up to the
observed run count. This is the standard binary runs test
([Wald and Wolfowitz](https://doi.org/10.1214/aoms/1177731909),
[NIST introduction](https://www.itl.nist.gov/div898/handbook/eda/section3/eda35d.htm)),
using the exact lower tail and no normal approximation.

|Panels|All|Nonconstant|Too few runs after correction|Timing majority missing|Above 5%, consecutive|Above 5%, circular|
|---|---:|---:|---:|---:|---:|---:|
|Native|65|63|11|8|5|5|
|Dedicated|579|329|14|48|6|6|
|Dedicated repeat|579|321|13|46|8|8|
|Full, one|579|402|6|143|1|2|
|Full, two|579|417|10|123|5|6|
|Full, four|579|417|22|78|7|8|
|Full, eight|579|393|39|61|8|13|
|Small, one|579|347|11|55|6|4|
|Small, eight|579|368|24|43|6|7|
|Sakila total|4632|2994|139|597|47|54|

"Above 5%" requires the same missing majority on the entire
assessment table. **No** uniform subset probability exceeded
5% in that group, as required by the exact finite sampling bound.
All 139 Sakila flags are spread over 82 release assignments.
The eight periods on a given assignment reuse the same requests.
Treating the assignments or flags as independent projects would
be incorrect.

|Panel and design|Expected passes|With panel support|Without a timing majority|
|---|---:|---:|---:|
|Native, uniform|50.390|50.362|0.027|
|Native, consecutive|51.925|51.161|0.763|
|Native, circular|51.620|50.790|0.830|
|Sakila, uniform|3771.502|3770.895|0.606|
|Sakila, consecutive|3782.885|3774.321|8.564|
|Sakila, circular|3774.563|3765.391|9.172|

These are conditional expectations on recorded rows. No extra
unsupported passes here were due solely to a missed veto. The
nominal timing guarantee cannot be transferred from randomly
selected rows to contiguous windows. Index case 27 has 98 votes
in 18 runs across 200 rows. Sampling 26, 34 of 175 ordinary windows
and 56 of 200 circular ones reach 18 votes. The exact probability
under a uniform 26-subset is 0.022013. Circular windows give
identical inclusion probabilities to every row, but their joint
inclusion probabilities differ from uniform sampling.

The [independent scheduling comparison](interleaving.md) tests
what happens on fresh measurements under a new random assignment.
These clustering diagnostics do not identify a cause, show that
every supporting decision is unreliable or recommend discarding
consecutive observations until a particular test passes.

## Reproduction

The [counts](../results/window-votes) are integer ratios at each
decision. Earlier nomination and assessment records are read offline.

~~~sh
python scripts/window_votes.py --out results/window-votes --verify
python -m pytest tests/test_vote_order.py
~~~
