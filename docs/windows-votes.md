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
