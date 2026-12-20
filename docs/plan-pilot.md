# Which timings can an index rollback share?

## Motivation and commitments before the new replay

The [stage pilot](stage-pilot.md) failed badly on both joined
query families. We know their outcomes, program text, detector
inputs and original plan-derived rankings. We have not built the
following equivalence classes or replayed a schedule derived from
them. These comparisons are exploratory. They cannot serve as an
independent replication of the choices motivating them.

A missing index on the inner table of a join may also change
queries nominally assigned to other edits. On each request, group
times for one query by the **physical plan for that query** in
each candidate schema. Compile plans without timing a query or
reading its output. Use the median within each group, rounded
as in the stage pilot. Use no estimate from a different request.
Keep the same guard, prospective action order, 20% threshold,
three-request nomination procedure, unpooled fresh measurements,
independent assessment and all original vetoes. Invalid pilot
outputs retain the original raw method for three candidates and
force abstention for more. Estimated requests carry zero weight
in confirmation and assessment.

### Input to the scheduler

For p candidates let V contain every singleton and pair. Include
the installed program 0 on every request. For each query take a
partition of {0} union V. In the SQL experiment plans are fixed
before the three pilot requests using SQLite EXPLAIN QUERY PLAN.
Use the same SQLite version as the experiment, databases, flags,
index definitions and queries. Compare the ordered tuples
returned by SQLite, including node IDs, parents and details.
No timings enter the partition. Use a regular key vector with
ticket 0. Check it against a second ordinary vector with ticket
1 and the original four edge bindings. Report discrepancies
rather than changing the representative. Share preparations by
schema. The number of preparations, schemas, and costs are
separate from the number of workload executions.

Plans are only a prediction of the scope for reusing a
measurement. Identical plan output need not imply identical
cost. Test for disagreement with the original one-stage model
before selection. For some query j, do any two versions with
the same bit j have different plans? For stages outside the
candidate set this requires a constant plan. This test has no
permission to inspect later measurements.

### Coverage problem

On **each** of three requests require at least min(d, |C|)
readings of every class C, counting 0 if present. Use d=3.
Thus a state that occurs in fewer than three versions must
be measured exhaustively. If all state costs on a request
are exact except for one arbitrary execution, the median
recovers each class of size at least three. A smaller class
does not have this guarantee even if we run every distinct
version on the request. A schedule cannot omit observations
from it under the stated requirement. d=1 is a separately
reported ablation with no protection against a timing error.

Minimize total executions while also physically exposing
every version at least once. Each row is a set without
duplicates. Write F for the family of feasible rows with 0
removed, including no requirement across requests. F is upward
closed. Let M contain its inclusion-minimal members and
f(X) be the minimum size of a feasible superset of X.

For the same partitions on all three requests the exact minimum is

$$
3 + \min_{A,B\in M}\left(
 |A|+|B|+ f(V\setminus (A\cup B))
\right).
$$

Indeed every solution can shrink its first two rows to
minimal subsets, transferring lost versions to the third row.
Adding a lost version there preserves its own feasibility and
costs at most what was saved. Conversely any two minimal rows
and a feasible extension of the uncovered versions suffice.
The proof also holds with a different family for each row and
f from the third row. Here use the common-partition case.
Compute f by taking minima over supersets, one bit at a time.
With n=|V| this last pass costs O(n 2^n), followed by at most
|M| squared lookups. We have n at most 15. Check against
independent exhaustive schedules on small partitions.

Break ties in the order of the binary masks of the first
two rows, then the third, with bits in candidate family order.
Include 0 in all three. At width three measure the entire
21-call pilot. At widths four and five use all 28 available
executions if feasible. To spend the remaining calls choose
an unmeasured (version, row) pair by fewest current appearances
of the version, then shortest row, then version index and row
index. Shuffle the order in an actual experiment. In this
replay use the archived relative order. No repair is proposed
from an infeasible width.

## Questions and controls

1. On the same direct and joined Chinook configurations (256
   each) and Sakila edits (960), retain the original
   three-candidate rankings and all denominators. Compare raw,
   own-stage pooling and plan-based pooling. Also try a fallback
   that uses raw if any plan depends on a different candidate
   bit and otherwise uses the original stage pilot. A second
   control groups by the set of named candidate indexes in the
   plan, ignoring all other details. A third uses a measured
   version's own reading when its class has fewer than three
   representatives, pooling the rest by full plan. Split results
   by the test for plan disagreement. This split is conditional
   on an eligible alarm.
2. For each maximum width (four and, for Chinook, five), choose
   the widest feasible prefix, falling back to the full three
   when necessary. Recompute once using d=1. Report feasibility
   and minimum cost before padding, number of pilot executions,
   actual width distribution and number of supported actions
   using a lower-ranked candidate. Do not let assessment choose
   which width to report. Compare the original three, fixed
   schedules from the first study and the adaptive schedules
   even where including more candidates costs successes.
3. Keep the supported complete rule count as the principal
   outcome. Count paired gains and losses, nominations,
   issued decisions without support, results at 500 bp and the
   same job-only alternative as in the stage pilot. Check all
   confirmations and assessments by independent enumeration.
   The comparison uses dense timing histories. A reduced schedule
   could change the physical timing distribution.
4. On eligible requests with omitted pilot versions, once all
   choices are frozen, compare their predicted and actual job
   durations on exactly the omitted cells. Compare the median
   absolute log ratio for full plan grouping, index-set grouping
   and own-stage grouping wherever the same schedule has
   enough information for each. Count separately when a method
   lacks a reading for a required state. This is a diagnostic
   of imputation on the pilot, never evidence of a successful
   rollback.
