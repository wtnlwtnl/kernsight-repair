# Can a persistent access-path loss protect the one-shot detector?

This study follows the [first SQLite experiment](catalog.md). On
Chinook, 176/512 changed deployments consumed their only alarm early,
and the smallest adequate rollback need not be the full installation.
We have seen those outcomes, the Sakila schema, key declarations,
row counts and file metadata. We have not inspected any query plans
or taken any timings for Sakila. This is an **informed new test** of a
specialized monitor on a second database and of the 80-call constraint
on larger edits. It cannot establish transfer to arbitrary code changes.

## Frozen design before plan inspection

Take the numeric keys and association tables from
[Sakila SQLite3](https://github.com/bradleygrant/sakila-sqlite3/tree/9394b42d13888c3d3d3d56cd7e9c84fadafb71c7)
at SHA256 `88c91a4a1a6b61f9d3f35904c0a173c887b25e73f20c3c2fdb073818c06f4268`
for `sakila_master.db`. Read immutable source tables only. Rebuild
the following private numeric projection from bound integer values.
Retain the usual primary keys, omit unrelated indexes, use no
ANALYZE, and switch the following six secondary indexes on and off.
The projected connections, not the source file, serve queries.
Each request is a serial job containing all six reports in this order,
each returning a count and an integer sum, zero on empty joins.

|Slot|Index on|Rows included by equality filter, then sum|
|---|---|---|
|A|film_actor.film_id|actor IDs for a film|
|B|film_category.category_id|inventory IDs for all films in a category|
|C|inventory.film_id|renting customer IDs across copies of a film|
|D|rental.inventory_id|customer IDs renting one copy|
|E|rental.customer_id|film IDs rented by one customer|
|F|payment.customer_id|inventory IDs for rentals joined to one customer's payments|

Uniform requests sample one distinct, non-null key per slot with
replacement from the indexed column. For the demand-shift check sample
uniformly from the top tenth of each key domain by result count, rounded
up and breaking ties by increasing key. Use an independent Python
relational implementation before timing for expected results. Verify
all versions on edge inputs (NULL, minus one, zero and one above the
largest value in each domain) during preflight. Check the retained
version and control again on these four inputs as an application veto.

With seed 24819371 enumerate all 64 initial assignments and all 15
sets of exactly four flips for **960 primary changed episodes**. Add
one random set of four flips per initial state with a shift to the
hot distribution at deployment (64). Add one sham for each initial
state in each workload (128). Shams declare four edits but reach the
same schema. Randomize the episode order. Use disjoint deterministic
tickets. Warm up three times under the initial distribution. Run
20 to 28 uniform observations with the count chosen uniformly and
concealed, then 12 observations on the installed version. Use the
[original reference and timing alarm](monitors.md) on the first 16
requests and do not refresh the reference. Calibrate only CUSUM
using 256 separate in-control traces of length 40, four per state.
Use the ceiling of 0.95 times 257 as the rank of the threshold among
combined-channel maximum statistics. All timings exclude oracle,
routing, instrumentation, storage and setup. Measure elapsed time of
the extra plan inspections separately.

### Alarm and action

After each job inspect EXPLAIN QUERY PLAN for each bound query.
Represent a plan by the set of the six named indexes actually used
by that query. The baseline set is its intersection over the first
16 requests. Require a query and index present in the baseline but
absent on **both** of the last two post-reference observations.
Require either that same query or the whole job to exceed its
respective fixed timing threshold on both observations. Take the
first such alarm, with no deployment timestamp. This rule will be
blind to growth with no access-path loss. The loss is a cue that
licenses testing a hypothesis. Only measurements can support an edit.

After the first eligible alarm supply the four candidate slots to
every ranker. Score the queries by their smaller positive excess
over the two observations divided on each by the larger of 20% of
observed time and the gap above the total time ceiling. Sum each
query score for every consistently missing index on that query.
Rank by this sum then by the signed two-observation projected
score at the slot itself, then by schema order. Pilot the top three
as singles or pairs and test one nominee on the existing sparse
[ordered path](ranges.md) within 80 timed executions. Anchor at job
time, improvement strictly over 20% and no more than 1.5 times the
sum of per-query reference medians. Record the active private
binding and reset it after the decision. An early alarm consumes the
episode. An absent alarm is an abstention. The oracle knows when a
deployment occurs solely to score or suppress early decisions.

### Common comparisons

On every episode independently collect 29 pilot/confirmation
requests and 64 assessment requests, randomizing the order of all
16 bindings on each input. This complete four-bit intervention
cube measures every smaller subset, including nonadjacent ones.
For each retained live choice additionally assess its own subset
family (including control) on **64 further independent requests**.
Compare the two checks and describe any schedule sensitivity without
attributing it to one cause. Keep the complete-cube results primary.
Require correct behavior and at least 33 hits for the action and
at least 33 proper misses separately for each nonempty strict subset.
Count ties separately, check support for the returned range and for
the box at five percentage points. Also record ordinary empirical
minimality, which counts a tied subset as unqualified.

The primary comparison on the same 29-request tables is the
persistent-loss-and-time rule versus the original combined timing
rule with the same ranking formula. Count supported returns out of
all 960, and count paired discordances. Report both sham populations
and changed hot episodes separately. Compare loss alone, calibrated
combined CUSUM, an always-test rule using the second observation
**after a known release**, and a combined timing rule restarted at
the known release with the original reference. Report early and
absent episodes, lag, pairing with opportunities, shortlisting,
nomination, confirmation, execution count and assessment. Also vary
only ranking (signed time projection, persistent-loss count, fixed
order) and compare the first-ranked singleton, confirmed without a
pilot. The competitors given a release marker have strictly more
information. Replaying alternative first alarms on common panels
estimates decisions from the same observations, not the effects of
changing the timing context. Include a static detector for *any*
observed plan change persisting on the same query, including gains.

Two further policy checks keep the monitor and rankings fixed. For
up to three edits, screen all 14 candidate actions and control
on one request. Take the first action in cardinality then rank order
with a hit and misses for every nonempty strict subset. Test it on
fresh blocks with the existing exact 0.05 design optimized at 0.8,
using at most the next 28 inputs and 65 further executions. For the
full four edits take no pilot and require all five votes for each
of 15 contrasts using exactly 80 calls. These are separate fixed
policies, never repeated attempts to choose the most favorable
claim. Check how often relaxing the target or dropping a query
cap would change an action using the same assessment inputs. The
statistical target pertains to an individual triggered decision,
not to the conditional fraction of retained choices that replicate.
No confidence generalization over databases follows from crossing
many assignments on the same six reports.

### Implementation and preflight

The [query code](../kernsight/sakila.py) builds a 663,552-byte
projection. There are 997, 16, 958, 4,580, 599 and 599 keys,
respectively. The ordinary and hot development requests with ticket
945110 and all four edge requests matched the independent answers on
all 64 states. Schema enforcement, prefix blindness and replay were
also checked on a tiny database and a mock whose first query depends
on slot D. Use Python 3.12.14 linked with SQLite 3.53.1 here.

The [chart](../kernsight/access_paths.py) computes its first alarm
from the full recorded stream for all policies. Every position uses
only that prefix. The live intervention follows completion of the
monitoring trace, so detection lag is measured in jobs and excludes
trial latency. For a gained path, require absence on the entire
reference and presence on both recent requests. The marked timing
comparator ignores readings until two installed requests are
available. For the monitored arms, compare a rejected early alarm
with a missed alarm separately. The code issues the same read-only
explain calls on calibration traces. The independent matched panels
start after reset of the private binding.

For larger-edit comparisons report the least cardinality with a
qualifying action, inclusion-minimal sets by size, and observed
actions with only immediate deletions failing to reveal a qualifying
proper subset. Use the complete-cube primary comparison, the
stage-constrained anchor, and the strict and relaxed corners of the
five-point box defined in [ranges](ranges.md). Do not select the
main target using these results.

~~~bash
# To measure again, in a fresh output directory on an available core
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 taskset -c 2 python scripts/path_trial.py --fetch
python scripts/path_trial.py --verify-source
# Archived data need neither SQLite access nor a specific planner
python scripts/path_trial.py --out results/paths --verify
~~~

## Observed transitions

[Aggregate statistics](../results/paths/study.json) count each
deployment once. Every row below except Live uses the same 29 inputs
for choosing the action and the same 64 fresh assessment inputs.
All start at **total time only**. Higher levels also cover stage deadlines. Opportunity requires some one- or
two-index choice reaching 33 hits on assessment. It is used for
analysis only. There were 641 such changes. Kept counts decisions,
and supported also requires separate positive evidence against each
smaller nonempty action. Lag is the median number of completed
requests from first installation to alarm, among timely alarms.

|Monitor|Early|Silent|Timely|Lag|Timely with opportunity|Pilot choice|Kept|Supported|Decision calls|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|Live, loss and time|0|99|861|1|641|652|579|564|50,012|
|Loss and time|0|99|861|1|641|650|568|558|50,081|
|Loss|0|92|868|1|641|651|568|558|50,246|
|Any persistent plan change|0|0|960|1|641|653|568|558|52,216|
|Time alone|115|75|770|1|571|570|502|494|44,323|
|CUSUM|19|100|841|2|629|628|550|541|48,633|
|Time with a release marker|0|83|877|1|641|651|568|558|50,437|
|Always after release|0|0|960|1|641|653|568|558|52,216|

* The aligned monitor gained **64 supported actions with zero losses**
  relative to timing alone. It gained 17 and lost none against CUSUM.
  It also used 5,758 more decision calls than time alone. Persistent
  plan loss without a timing condition, any plan change and both
  marker-aware alternatives matched all 558 successes. Time mainly
  avoided unnecessary trials on this panel. A plan monitor cannot see
  a regression without a plan change. Plan recording took 1.352 seconds
  over 34,659 observations, 1.22% of the 111.154 seconds of job time.
* Holding that monitor fixed, projecting recovery from time alone gave
  500 supported actions, counting persistent losses gave 548, and using
  schema order gave 401. The aligned ranking had 58, ten and 157 gains,
  with no reverse losses. Its first choice was sufficient in 504 cases
  versus 318, 414 and 50. Just testing that first index without a pilot
  retained 487 actions, 486 supported, in 35,774 calls. It won three
  and lost 75 against the usual pilot. These figures isolate ranking
  and nomination, separately from the change in alarm.
* Of the 568 dense decisions 558 had assessment support at the initial
  requirement, five contained an unnecessary action, three missed the
  performance goal and two had a tied subset. Of the 558, **496**
  would fail when all individual deadlines are added. At the exact
  returned level 552 decisions survived. At five points 34 of 36 did.
  These replays reuse the same measurement panel for both selection
  and assessment schedules, with distinct inputs.
* The 64 changes with demand shift yielded 37 supported decisions with
  plan loss and 35 with time, two gains and no losses. All 128 shams
  were silent with the plan rules. Time alone signaled before the
  declared deployment in seven and after it in eight per sham group.
  Neither sham group had a retained action under any method.
* The separate **physical** trial retained 579 actions with 564
  supported on the independent full panel and 566 on the additional
  small panel. The full panel alone supported seven and the small
  panel alone nine. Through the exact reported level, support was
  450 versus 541. Of the 142 claims reaching five percentage points,
  47 and 130 survived respectively. The request tickets and order both
  differ. A randomized schedule comparison is needed to interpret
  this discrepancy. No favorable reassessment replaces the first.

### How many changes are actually needed?

Cells count the least action size meeting the performance criterion,
even if a proper subset ties. The row sums are all 960. The strict row requires over 25% savings and all limits at 1.45
times reference. The relaxed row requires over 15% and a total
limit of 1.55 times reference, without stage deadlines.

|Criterion|None works|One|Two|Three|Four|
|---|---:|---:|---:|---:|---:|
|Job only|251|551|90|58|10|
|All stages|849|62|34|13|2|
|Strict|869|54|25|11|1|
|Relaxed|204|576|125|44|11|

There were 648, 109, 64 and ten inclusion-minimal job solutions
respectively by action size, across all settings. No qualifying action
had a hidden smaller solution with every immediate deletion failing.
Screening up to three with one input gave 581 decisions, 568 supported,
including 22 triples, in 54,027 calls. It gained 26 and lost 16 against
the two-edit policy. Reversing all four with five perfect votes gave
two supported decisions in 68,880 calls. Many four-index actions
met the performance criterion (330), but only ten were minimal by
the observed criterion. Restricting all four changes to move together
cannot recover the smaller choices.

The job observations were interrupted twice. Checkpoints held 33 and
292 deployments respectively. Earlier run counters showed 227 and
1,422 seconds, plus calibration outside the initial counter. The last
segment including validation took 4,561 seconds and a peak individual
process RSS of 266 MiB on one CPU. These counters exclude time during
the interruptions. The source-level replay checked all 1,152 cases
against the same SQLite build after the final segment.

~~~bash
python scripts/path_study.py --out results/paths --verify
# A fresh CSV can be requested with --decisions runs/sakila-comparisons.csv
~~~

The separate [deadline study](deadlines.md) starts with all six
query deadlines. Its denominators and success counts answer a
different question about the same deployments.
