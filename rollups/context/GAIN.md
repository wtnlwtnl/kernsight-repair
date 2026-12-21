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

## Further check after seeing the two-category results

The cheapest ordering for the binary question so far is sorting by
reported total. Repeat the replay after pooling the two reported counts
per member. This keeps that ordering but removes some information
available to the stopping decision. Recompute the minima under this
weaker model as well.

## Computation and proof

Write V for the observed union and M for the largest observed row,
both starting empty or zero. Let v₁,v₂ be the sizes of V by category,
r₁,r₂ the counts still unseen and bᵢₜ the two bounds in each unopened
row. Missing bounds allow every target key in that category. Treat
the maximum over no rows as zero.

The smallest feasible gain is

```text
|V| − max(M, maxᵢ [min(v₁,bᵢ₁) + min(v₂,bᵢ₂)]).
```

A row cannot cover more of V than this maximum. Keys outside V cannot
reduce the number it misses inside V. To attain the bound, let the
best unopened row take its allowed share of V and leave the rest of the
unopened rows empty. Taking no new matches also works when M wins.

For the largest possible gain, let aₜ = min(rₜ, Σᵢ bᵢₜ). If fewer than
aₜ distinct new keys in category t are covered, some unseen key and some
row with room in that category remain. Matching that key there increases
the union by one and the largest row by at most one. Repeatedly do this
for both categories, then drop duplicate and already known matches from
unopened rows. This cannot reduce the gain. To cover both demands with
smallest peak row size, find the least integer L ≥ M satisfying

```text
Σᵢ min(L,bᵢ₁)          ≥ a₁,
Σᵢ min(L,bᵢ₂)          ≥ a₂,
Σᵢ min(L,bᵢ₁ + bᵢ₂)    ≥ a₁ + a₂.
```

For sufficiency, supply a₁ and a₂ units from the source to the two
category vertices. Give edges to each unopened row the corresponding
capacities bᵢₜ and each row an edge to the sink of capacity L. For any
fixed set of categories on the source side of a cut, each row contributes
the smaller of L and the sum of its capacities from that set when placed
optimally. The three inequalities are exactly the nonempty category
choices in the minimum cut test. Integral flow supplies distinct keys.
The largest feasible gain is therefore |V| + a₁ + a₂ − L. This argument
uses two disjoint categories and unrestricted assignment within them.
It cannot be used with overlapping categories without changing the model.

[The implementation](../src/gain_bounds.py) sorts the capacity list for
each cut and solves its smallest integral level by removing saturated rows.
The combined time per update is O(n log n) for n rows, given the new
counts for the observed union. The hindsight search enumerates subsets
of the rows that could have hits. It is exponential, is separate from
the inspection policy and has at most 15 eligible rows on this sample.
The tests compare both extrema with every completion in 855 three-row
two-key states and 300 larger generated states. A row with no remaining
potential for the union might still improve M. Skip it for gain only if
its maximum total cannot exceed M either.

## Findings

The [summary](../results/gain_summary.csv) counts cumulative inspections
across the 73 original panels, conditioned on a scan of all summaries.
The union row repeats the [other experiment](STOP.md). Each row uses
its own stopping condition. None of the hindsight orders is available
at run time.

| Question | Minimum with hindsight | Path | Displayed total | Remaining capacity |
|---|---:|---:|---:|---:|
| Is G positive? | 84 | 119 | 85 | 87 |
| What is G? | 148 | 161 | 152 | 150 |
| Which matches are attainable? | 175 | 193 | 182 | 180 |

* Without opening any details, 29 panels already have G = 0, including
  eight with one target key. Empty unions count as zero. On 31 positive
  panels, the displayed-total order uses 63 details against a minimum
  of 62. On the other 42 it reaches the minimum of 22. In #167019 it
  opens #166972 between #166885 and #166896. The middle row adds
  nothing. This is the single extra inspection. These comparisons give
  little support for using the more involved order to decide the sign.
* In #165760, before opening details the gain is in [0,64].
  Two details by descending count narrow it to [31,58]. Five show it
  is exactly 54. At the binary stopping point the complete union is still
  uncertain for 42 of the 73 panels. In the six later panels both count
  orders use three inspections to decide either the sign or the amount,
  compared to seven to identify the union. Four require no opening to
  settle the sign. These are repetitions on a small subsequent window.
* Pooling the categories in a [follow-up check](../results/gain_pooled_summary.csv)
  takes 89 details to decide the sign in descending-total order, against
  a minimum of 85. The original union search also determines G in all
  73 panels. With pooled counts it leaves #166924 uncertain. Two opened
  rows cover all seven keys, the best covers six, and a third permits
  seven by total. Its actual summary permits only secondary keys.
  One target key is primary. The separate bounds rule out a single
  row covering everything.
* [Per-panel answers and hindsight witnesses](../results/gain_panels.csv),
  [intervals at each step](../results/gain_steps.csv) and
  [pooled replay](../results/gain_pooled.csv) retain the cases where
  continuing is unhelpful. Intervals are identification bounds under the
  summary assumptions. There is no confidence level, no guarantee under
  stale counts and no measurement of actual reader effort.
## Direct decision without computing the amount

After the replay we replaced the call to the numerical envelope in
[the binary check](../src/sign_errors.py) with a direct test. Rerunning
that check on all 79 complete panels regenerated the previous panel,
fault, summary and stress tables byte for byte. This simplification is
for the question G > 0 under upper bounds only. The full amount and
its witnesses still use [the bounds](../src/gain_bounds.py).

Write V for the union of observed matches and m for the largest observed
match count, initially zero. Use only inspected matches, the partition
of the targets into categories and bounds on unopened rows.

1. **V is empty.** Check whether at least two unopened rows can match
   something and whether their combined support includes at least two
   distinct target keys. If either test fails, G = 0. If both hold,
   assigning one distinct key to each of two rows gives G = 1, whereas
   leaving all rows empty gives G = 0. To see that the assignment is
   possible, take any two active rows. If their only possible key is the
   same singleton, a third row supports a different key. Checking the
   size of the support requires no list of feasible row pairs.
2. **m = |V| > 0.** A row already contains all observed keys. If a new
   key is possible, an unread row can take just that key. This changes
   the gain from zero to one. Otherwise the answer is zero.
3. **m < |V|.** Empty unread rows preserve the gain. The only way to
   eliminate it is for an unread row to contain all of V. If a row
   has enough room in every category, give it V and leave every other
   unread row empty. Otherwise every completion has positive gain.

Each test takes a single scan of the effective bounds. For fixed
categories it costs linear time in the number of rows after updating
V and m. The argument works with more than two disjoint categories.
The [tests](../tests/test_sign_errors.py) include enumeration on all
855 small two-key states and 400 generated states with three categories.
The independent replay, tool and numerical bounds keep their separate
implementations.
