# When is it possible to decide that the best single row misses something?

Exploratory plan, 21 December 2026 UTC. The article has described a
[stopping rule for finding the union](STOP.md). We have seen its results
and those of the main analyses, and counted the number of subsets of
positive or unknown rows to check feasibility. No new replay has run.
This is motivated by a mismatch between the union objective and RQ1.

If two observed rows match {a} and {b}, the union may already be known
to be {a,b}. A third row permitted to match two keys might cover both,
so we cannot yet say whether a single comparison could have sufficed.
Conversely, if every row can match at most one key, seeing {a} and {b}
settles the question even if a third row could add {c}.

## Information and decisions

Use the same two categories, upper bounds, exact row observations and
unit cost as the union exercise. Assume all counts have been read.
Unknown counts are unrestricted. In each state compute the sharp
minimum and maximum of G, the size of the union less the largest
individual match count. Recompute after each inspection. The primary
decision is whether G is strictly positive. The stronger decision is
to know its exact value. Separately check whether stopping on the union
settles either question.

Unopened rows may choose arbitrary subsets respecting their two bounds.
An observed row is fixed. For the minimum let just one pending row
cover as much as possible of the known union, or leave all empty.
For the maximum add as many still unseen keys as permitted per category,
then assign those distinct keys to unopened rows while minimizing the
maximum row size. Test both formulas against exhaustive completions
including repeated categories, zero bounds and unrestricted rows.

## Replay

Compare both decisions on all complete panels in the original and
subsequent periods. Start before the first detail. Compare path order,
descending displayed total and the existing remaining-capacity choice.
Resolve ties as in the union experiment. Each skips a pending row that
can neither increase the observed union nor exceed the observed maximum
row size. If all remaining capacity scores are zero, the adaptive choice
uses the largest possible row first, then path order. Compare to separate
hindsight minima by enumerating all subsets of pending rows with positive
or unknown counts. Report total inspections, outcomes known without any
details, gaps to the minima, and examples where the objectives diverge.
No new data, no claim of independent testing, no charge for CI work.
Retain negative comparisons to simple orders. The goals require different
information. No one order is assumed optimal.
