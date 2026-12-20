# Price of a conditional decision, and a fixed backup

The existing [conditional trials](deadlines.md) use the full
confirmation schedule. We now check how much work is needed to
reproduce their answers. We have seen all published single-column
calculations, two-option results in the [multi-operation
analysis](multi-operation.md), the initial mixed-release, repeat,
one-call, linked, DuckDB and Chinook results, and timing counters
for Sakila and Polars. We have not seen the latter two studies'
outcomes. Neither their measurements nor their live algorithms change.

## Fewer calls on a fixed observation table

Use the exact same three pilot requests, S and labeled cases, all
vote cutoffs, endpoint grid and fresh inputs as in the [main
study](deadlines.md). Before each request let U be the greatest
potential level after crediting every unread cell as favorable
to each required condition separately. A favorable vote on one
condition can be incompatible with a favorable vote on another.
This calculation only needs an upper bound. For a column with t
observations check its recorded votes against k−(n−t). A veto on
S removes every level. An invalid output of an action returned
only by the complete policy removes positive levels. Keep the
all-stage anchor if indicated by the actual votes.

If U is negative, stop. Otherwise always run the control and S.
While U is positive retain every action in the rule on every
request for the output check. Retain every other nonempty subset
unless its recorded prefix already has k favorable votes at
every obligation of level U. Use the same [mask intersection
calculation](deadlines.md) on that prefix. Never look at outcomes
from the next request before choosing its set of bindings.

This reproduces the report on every fixed, complete input matrix.
U can only fall. An arm whose obligations are settled through U
cannot prevent a later attainable report and cannot veto it. When
U becomes zero, only the anchor matters. At the horizon every
remaining requirement has its actual votes or was settled when
removed. Check independent behavior outcomes only after the timing
report. A late mismatch on a secondary recommendation can leave
an anchor while vetoing the complete policy.

Compare to the same procedure with U capped at zero. It implements
the [optimal anchor schedule](optimality.md). For both procedures
the same observation first makes that anchor impossible. Any subset
the anchor still needs has fewer than k observed misses at the
anchor, so the conditional procedure needs it too. The two schedules
therefore need identical controls and S, with at most n−k extra
observations of each singleton. A pair at 10 of 13 costs at most
**six extra executions**, a singleton zero. With 12 of 16 the
bound for a pair is eight.

This bound is sharp. Let all three stage limits be 30, with a
total limit of 90. In every pilot and confirmation row give the
control durations (120,10,80), both edits together (10,10,10),
one alone (10,10,60), the other (60,10,10), with all outputs valid.
Both singletons appear in the complete, successful rule. Omitting
any one of their executions could hide an output veto that would
remove this rule. The anchor needs only ten observations of each
singleton. The price bound applies to the worst case. No claim
of exact instance optimality is made for a multi-action certificate.

Reconstruct every study with the remaining arms hidden, replay
checks and assert the *same* level on the dense schedule. Record
the distribution of extra calls, episodes paying the maximum,
early rejections and savings relative to full evaluation. Physical
stability under changing the binding set is a separate empirical
question addressed by the [randomized experiments](grouping.md).

## A stricter fallback without reducing the original reports

A conditional rule may fail because one selected singleton does
not suffice, even with no operation deadline. A constant rule can
be correct in precisely that situation. We cannot try both with
the ordinary cutoff and pick a favorable answer. Compare a second
procedure, using only the same complete confirmation observations.
It applies only to pairs with at least one pilot exception. The
original procedure always has priority. If its timing evidence
only supports the anchor, consider keeping S under every choice
of deadlines. Demand k' valid misses at no deadlines by each
singleton in addition to the k-vote anchor test. At positive
numerical radii require k' votes on **all** conditions of the
constant test, including S. No second search, fresh inputs or
lowered original cutoffs. No fallback triggered by external
behavior checks. A valid output is still required.

For q = 1/2 write p(n,k) for the one-sided fair binomial tail.
Use the smallest integer k' such that p(n,k) + p(n,k') ≤ 0.05.
For 10 of 13 this gives 12, for 12 of 16 it gives 13. If the
anchor is false, every answer requires passing its ordinary
test, costing at most p(n,k). If it is true, an error on the
primary rule costs at most that same probability. For the backup,
a false complete rule at the original numbers must then have a
false singleton miss condition. Any later first false level also
requires the stricter test. Thus a union bound controls the
probability of any false returned level. This design uses only
the slack of the discrete test. It never withdraws a primary report.

For the nominal numbers the cutoff cannot be reduced, even with
one gate. Take the preceding example, always keep the second
singleton slow (120,10,80) and let the first independently take
(10,10,60) or (120,10,80) with equal probability. Consider a
pilot that sees the first alternative at least twice. The anchor
is true, but at no deadlines a singleton has exactly half hits
and half misses. A complete answer is false in either direction.
The primary is issued for at least k successes, the backup for at
least k' failures. The tails are disjoint. At n=13 the ordinary
cutoff on both sides costs 756/8192, using eleven on the backup
still costs 470/8192, and twelve costs 392/8192. These are per
trial, conditional on the pilot. Other information models, randomized
tests or tradeoffs against the primary power can differ.

On the same recorded inputs compare full conditional reports at
the nominal numbers with and without this backup, and count any
unsupported additions, withheld anchor failures and gains at
five points. Include an uncorrected backup only to evaluate its
behavior. Do not use it as a recommendation. This backup experiment
charges the complete schedule and is separate from the sparse
schedule above. All analyses are secondary. Neither changes the
original reported contrast.

## Fixed-table results

All replays gave the dense decision and the same final level with the
same checks. Counts include pilot and confirmation jobs. The last
two columns count episodes that paid anything extra over the anchor
or paid the entire upper bound.

|Source|N|Full|Anchor|Conditional|Extra|Paying|Maximum|
|---|---:|---:|---:|---:|---:|---:|---:|
|Discovery|336|18,214|16,701|16,936|235|57|22|
|Repeat|336|19,912|18,335|18,639|304|73|26|
|One call|336|18,538|16,892|17,131|239|64|16|
|Linked|288|5,808|5,008|5,020|12|3|1|
|Chinook|512|8,219|7,789|7,795|6|2|0|
|DuckDB|56|1,965|1,640|1,646|6|2|0|

Early termination was possible on 47, 49, 53, 27, 17 and 11
proposals respectively. A complete policy can use a subset as an
action in its own right. The need to check those outputs accounts
for additional cost over the [fixed action ranges](optimality.md).
For example the discovery series used 235 extra calls here versus
14 when no change of action was allowed. These are simulated savings
on recorded inputs. The physical decisions in the original studies
are unchanged.

Separate complete-table comparisons allowed a backup on 25, 26 and
23 historical episodes and three DuckDB jobs. None of them survived
the stricter count. Reusing the point cutoff on the backup would
have returned one additional rule on the repeat. It lacked support
on the assessment. All other costs and theorems concern the primary
rule alone.

[Implementation](../kernsight/deadline_trial.py) ·
[Backup calculation](../kernsight/backup.py) ·
[Measurements](../results/deadline-cost/)

~~~bash
python scripts/deadline_cost.py --source discovery --out results/deadline-cost --verify
python -m pytest tests/test_deadline_trial.py
~~~
## Polars

On the [primary triples](engine-change.md), the complete decision
schedule used 15,328 job executions. On the same table the optimized
anchor would use 11,182, and the complete rule 11,185. Two jobs paid
the three additional calls and 167 proposals could stop early. Cost
is low partly because no complete rule passed. For the three secondary
pair populations (same size, larger and later) the corresponding
full / anchor / rule costs were 2,688 / 2,062 / 2,065,
132 / 132 / 132 and 4,244 / 3,032 / 3,044.

## Sakila

At the original all-deadline goal, 861 alarms led to 124 proposals
on 960 changed jobs. Complete schedules required 24,529 executions.
Anchor pruning needed 22,688 and conditional pruning 22,717.
The extra 29 arose on eight proposals, one paying the full six.
Both alternative fallback policies were eligible in two cases
and recovered none. No active proposal on a hot transition needed
more than the anchor schedule. [Recorded costs](../results/deadline-cost/paths.json).
