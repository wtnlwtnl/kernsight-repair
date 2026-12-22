# What budget is sufficient before seeing the replies?

22 December 2026 UTC. This exploratory question follows the
[optimal certificates](GAIN.md), [order analysis](ORDER.md) and
[reuse check](REUSE.md). Those outcomes and several example traces
are known. The decision procedure in the live checks remains fixed.
No new measurements or feedback from real users enter this analysis.

The fewest rows proving an answer after the fact is a lower bound on
how much a reader could have spent on that particular panel. A team
reserving time before it reads any detail faces a different problem.
For **each specific state**, what is the smallest number of additional
details that guarantees an answer no matter what those details reveal?
This is different again from a worst-case ratio over arbitrary panels.

## Model

Use only the observation model with valid upper bounds. Each unopened
row can return any subset of the target keys respecting its two caps,
independently of the other rows. In particular, a row can return no
matches. Each answer is final, complete and costs one view. A missing
bound is unrestricted. This result does not cover forced nonzero
matches, unreported cap violations or a service that fails to answer.
A strategy may choose its next row using all visible information and
must be correct for every legal completion. Take the maximum over
replies and minimize over deterministic strategies.

## A direct calculation

Let V be the observed union, v its size and m the largest observed
row. Use only the question of interest. The reserve for an already
decided question is zero. Otherwise let

* E comprise the unopened rows able to match a key outside V,
* C the unopened rows able to match **every** key in V, and
* B the unopened rows able to match **more than m** keys inside V.

These sets are easy to count from the caps and the sizes of the
two parts of V. The following sets give exactly the rows one can
be forced to read. The reserve is the size of the indicated set.

| Decision still open | Rows to budget for |
|---|---|
| Which keys have any match? | E |
| How many extra matches G? | E ∪ B |
| Can one PR cover the whole union, if m = v? | E |
| Can one PR cover the whole union, if m < v? | E ∪ C |

Reading the listed rows always suffices. A dismissed row cannot add
a key. For the amount it can never raise the observed maximum. For
the binary decision, if no winner covers V, it cannot cover V or
any later superset either. When a winner already covers V, a row
confined to V cannot affect whether any winner covers the final
union. Repeating the rule after every reply is safe.

For necessity, the following arguments show how to force **all**
listed views on a single path for any strategy.

1. For the union, answer empty. Any unread row in E might add a
   key. For the amount with v positive, again answer empty. A
   singleton new key would raise G by one because m is at least
   one. A row in B could instead lower G without changing V.
2. For the binary question with m = v > 0, empty answers also
   force every row in E. A single new key alone breaks the tie
   between the largest row and the union.
3. For m < v with the binary question unresolved, C is nonempty.
   Answer empty until the strategy asks the last row in C. A
   completion with no new matches gives positive G, but that
   remaining row could still cover V. Reply with exactly V on
   this last row. The preceding argument forces every remaining
   row in E. A row may belong to both sets and costs only once.
4. With v = 0 and the sign unresolved, at least two rows could
   match something and together they can reach at least two
   different keys. Give empty answers up to the first query
   whose **empty** answer would resolve the question. On that
   query return a singleton x instead. Choose x so that every
   remaining active row could return a singleton different from
   x. This is possible. Either there is just one active row left,
   or every remaining row can reach only the same single key.
   The queried row and the remainder together could still reach
   two distinct keys just before the query. Empty replies now
   force every remaining active row by step 2. Deciding the
   amount also decides the sign. At v = 0 the sign is settled
   precisely when the amount is fixed at zero.

The adversary is compatible with a single completed table for each
deterministic strategy. It never needs the right to change an opened
row. The same proof gives a sum instead of a cardinality if every row
has a fixed, known, positive cost. No such prices were measured here.

## Checks and scope

Before tabulating new results, fix the following checks.

* Compare with a separate minimax recursion on small panels. Enumerate
  full row replies and stop only when all final answers agree. Check
  partially observed states and a nonuniform price vector too.
* Use the original and next-week complete panels separately. Tabulate
  the initial guaranteed total for each question, the corresponding
  minimum in hindsight and observed views in the original replay.
  Use displayed-total order for the binary decision and capacity
  order for the amount and union. Count panels on which any question
  is resolved by the summaries alone. Check the reserve along the
  original traces. Keep any redundant views visible.
* Report the change in the guaranteed number of future views after
  one actual inspection for a decision still open at the start.
  Count that inspection in comparisons of total budgets.
* Keep actual measurements fixed. Never treat an adversarial
  completion as observed, alter the live evaluation strategy, or
  equate a view with a build or a unit of elapsed time.

## Observed and guaranteed views

Run `python -S src/reserve_results.py` after `src/gain_bounds.py`.
The [summary](../results/reserve_summary.csv) aggregates the
[panels](../results/reserve_panels.csv) with one vote per rollup. Every
row of the [step file](../results/reserve_steps.csv) gives the still
needed PRs *before* revealing a new answer. Open [the demonstration](../attention.html)
and expand the remaining budget to see these IDs. With a changed
count or cautious mode the bound is inapplicable and hidden.

| Window and question | Already settled | Minimum on observed answers | Actual replay | Needed to guarantee | Updated after one |
|---|---:|---:|---:|---:|---:|
| Main, G positive? | 29/73 | 84 | 85 | 201 | 156 |
| Main, exact G | 29/73 | 148 | 150 | 201 | 157 |
| Main, union | 4/73 | 175 | 180 | 234 | 187 |
| Later, G positive? | 4/6 | 3 | 3 | 8 | 3 |
| Later, exact G | 4/6 | 3 | 3 | 8 | 3 |
| Later, union | 0/6 | 7 | 7 | 12 | 7 |

For the binary question the 44 initially unsettled main panels
consumed 44 first queries. A total of 112 more would then suffice
for any continuation, or 156 including those first queries. This
is a strict reduction on 14 panels. For example, in #165760, five
of the 24 summaries allow a match. The actual first two responses
already rule out any member covering the entire union, but three
more views can still be necessary to give the exact G. No view on
the three original traces at a still-open state lay outside its
current reserve. We have checked all 665 recorded states. The second
window is small. Its results are descriptive.

The [independent tests](../tests/test_reserve.py) examine 43,146
states across three-row games with 1 to 3 keys. For each fixed
set of caps, they enumerate every allowed reply and work back
from the concrete terminal answers. A nonconstant answer requires
minimizing, over queries, that query's cost plus the largest
remaining cost among replies. Both the unit-price case and prices
4, 9 and 16 per view reproduce the formula on each state. Rerun
from the study root with

```sh
PYTHONPATH=src python -S -m unittest discover -s tests -p test_reserve.py
```
## Extension to error allowances

22 December 2026 UTC. The three exact-cap budgets above, the
[existing safety analysis](ERRORS.md), the paths followed on the
unmodified records and several examples are already known. We have
not yet computed the remaining worst-case costs under the two error
allowances along those paths.

We will use the same unit costs and outcomes. Include both cases
from `triage.py`, a single excess match and a single arbitrary
misreported row. Derive remaining budgets, check them against
decision trees and report how many *more* views one would need to
reserve on the original records. Check the point after the first
step of the existing replay and the point at which the reader would
stop if it trusted all counts. Keep this path fixed for comparison.
If the earlier rule would stop immediately, both points refer to the
initial state. These are counterfactual costs of guaranteeing an
answer. We are not estimating the frequency of bad summaries.
