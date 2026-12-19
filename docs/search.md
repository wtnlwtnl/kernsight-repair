# Separating candidate search from confirmation

This extension is fixed after the [independent collection](landscape.md).
Mixed timings are in progress. We have seen the counter, the workload
schedule and elapsed wall times. We have not computed comparisons on those
observations. Keep all prior plans, thresholds, and negative results.

A deterministic reduction can be good at shrinking an already effective
intervention. The difficult first step here is finding *any* working
intervention. If an optimized release contains both beneficial and costly
changes, restoring all components may miss the target even though one
reversal works. Also, evaluating more candidates in a pilot can select
an action with a fortuitous win. To separate these effects, compare the
following searches in the **same** three-block pilot using the same alarm
and timing limits as the [nested claim experiment](grades.md).

* Size first is the registered singletons-then-pairs pilot in projection
  order. To assess the value of its order, repeat with the reverse order
  and in physical slot order, without seeing labels. For comparison with
  optional sequential search, also record the number of pilot arms up to
  the first qualified action. This is a lower information cost, assuming
  trial results are invariant to changed measurement order.
* Run [ddmin](https://doi.org/10.1109/32.988498) on the three slots in
  the projection order, with the same [implementation](../kernsight/reduction.py)
  as the deterministic experiment. Also reverse that order and try iterative
  one-at-a-time deletion in both orders. A pilot predicate is true on
  at least two timing successes and valid output on all three requests.
  A failed full reversal, an irreducible triple or a set with an output
  failure in the pilot cannot be nominated. The two-slot limit constrains
  what can be retained. All three slots may be tried in the replica.
* Try a direct adaptation that can start even when the full reversal
  misses. Run ddmin on each two-slot set in priority order until one
  returns a valid singleton or pair. If no pair works, try the singletons
  in order. Cache predicates within the search. Also run ddmin starting
  with all changes, falling back to that pair search on a failed full
  predicate or a triple. These are pragmatic adaptations, separate from
  the classical reduction.
* Compare with an aggressive alternative. Among all eligible arms of
  size at most two with a majority of valid hits and all outputs valid,
  nominate the one with the highest median paired fractional reduction
  on these same three requests, breaking ties by size and priority.

For each method try **both** a restoration-only check and the complete
nested check with a level-two threshold for retention. Use the same
number of blocks, the same cutoff and the same chronological subsample
for all methods given the same confirmation condition and action size.
Use 26 blocks for pass only and for singletons, and 13 for pairs with
subset checks. With three pilot requests on all eight configurations this
costs at most 76 executions including confirmation. The size-first and
fastest pilots need only 21 executions. Report both the complete pilot
cost and the lower number using memoized sequential search. The common
block schedule rules out using the saved calls for more observations.
Do not treat a pilot miss as evidence for a larger set in confirmation.
All confirmation checks use fresh data. Do not switch actions again.

Use [mixed releases](mixed.md), the combined monitor and the projected
limits. Report both primary contracts on the 336 single and double
reversals, plus stress and control strata. Retain all missed alerts.
Give paired counts for held minimality, excess, late decisions,
overlap with actual changed directions and held invalidity. Count
separately the first predicate failures and how often they occur
alongside a pilot opportunity. Compare the two retained actions with
the same 20 unused assessment blocks. Do not attach a statistical
guarantee to the search algorithm. No study cases count as independent
source repositories. The outcome of a filtered offline replay is
conditional on the timings of the physical eight-arm experiment.

## Mixed-release search results

[Complete comparison](../results/mixed/search.json). Under the per-worker
contract, the combined alarm allowed 278 trials. A pilot opportunity
existed on 238. The entire release failed on 182 of the 278, including
146 of the 238 pilot opportunities. A full-seeded ddmin search confirmed
71 minimal actions and kept one late result. Allowing the fallback
restored 187 minimal actions, including 116 on missed full starts, with
one excessive and two late. Searching pairs as starting points and size
first also returned 187 minimal outcomes. Under this contract, reversing
the size-first order or using physical slot order likewise left 187.
Search order by itself does not explain the gain over a full-seeded
search. Seeding with the full set makes sense only if it already qualifies.

At the same nested confirmation rule, the size-first and pair-first
searches required 17,060 observations each with a complete pilot,
versus 14,591 and 14,840 if their pilots could read cached queries
sequentially. The full-seeded ddmin version needed only 10,934, or
6,770 with memoized sequential queries, and abstained more often.
The fastest majority rule with pass-only confirmation kept 199 minimal,
11 excessive and four late actions. Its matched control using the nested
rule kept 187 minimal, one excessive and two late.
