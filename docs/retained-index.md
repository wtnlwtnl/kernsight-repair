# Keeping the calls fixed when a third index changes

## What was confounded?

The [balance calibration](balance-sql.md) changed the load on
the two slower stages at the same time as the third stage's
speedup. Moreover the [pilot replay](stage-pilot.md) screened
proposals using a denser experiment. We know the results of
both and the failures when pooling across join plans. We have
not measured any of the new periods below. Use the independent
Chinook reports, no joins, in private schemas. Compare the
same saved call counts, keys, allowed edits and old indexes
under two deployments. Keep an extra beneficial index out of
the rollback menu. This is a controlled test of a mechanism.

## Paired physical intervention

Use all 28 unordered pairs A,B and their existing balanced
30% profiles, including every infeasible calibration flag.
Use the exact placement, call counts and columns A,B,C,D in
the old calibration. Let E be the first other column in
schema order. Execute all the same queries under both
conditions. Query A, query B and the sequence C,D are the
three stages. Treat E as belonging to the third stage. It
is a real secondary index change outside the report keys
and a negative control for ranking.

* The previous configuration enables all indexes except C,D,E.
* Both deployments remove A and B and add E. The treatment
  also adds C. Leave D unindexed throughout.
* Allow reversals of A,B,E only. C is a separately managed
  change, unavailable for rollback. Returning A,B on the
  treatment side can therefore make the job faster than the
  original without changing which queries are executed.

Run four windows per pair with 0, 4, 8 and 12 unchanged
monitoring requests before deployment. Shuffle the 112 pairs
of periods, along with one separate sham period per index pair
(28, no change throughout), by seed 172640. Immediately before
each pair of periods draw a random bit with the system random
generator for treatment-first versus treatment-second. Periods
are consecutive within a pair. Regenerate the schema from flags
in private memory, select the connection by flag, preserve the
same warmed state strategy in both conditions. Do not rematch
based on noise. Vary inputs between windows but use identical
requests at the same position and phase in both periods.
No old key-stream tickets may reappear from calibration or the
earlier study. The number of **index pairs remains 28**.

## Procedure

Time every operation on one CPU, primary clock monotonic wall
time. Retain the thread clock for a separate timing diagnostic.
Use the same independent value checker and special-key guard
as the calibration study. An invalid output stops the experiment
and must be reported. Do not condition on a favorable rerun.

1. Run three warmups and sixteen old reference requests. Use
   the [serial matched alarm](serial.md), flipping a fresh
   independent bit before each old/live pair. Use the old
   version in both slots through the given onset. Stop at
   the first alarm, or 24 pairs. An early alarm closes the
   window. A sham never enters screening. Rank the three
   stages using the original projection at the first
   timely signal and only the live prefix. Freeze the stage
   references to 1.5 times their old medians.
2. After a timely alarm run the ordinary 21-call pilot with
   random permutation of all seven versions for each request.
   Pool stage readings within requests as the primary method.
   Also apply raw screening. Test the rule, Fixed and Switch
   for each, and record when a rule cannot pass under any
   timings. Grade each with the original first alarm, total
   20% saving target and randomized order confirmation.
   The pilot never uses identities of the slower changes.
3. Prepare all policies **before** measuring any confirmation.
   For each distinct viable anchor confirm its full subset
   family once per new request. Use all 52 calls. Shuffle
   distinct anchors, then use an installation-first template
   with random permutation of the edits and a fresh fair bit
   to reverse the entire template per request. Only these
   versions run in this phase. Apply [order-range](order-range.md).
   Keep all orders and decisions. Each individual method uses
   at most 73 post-alarm calls excluding separate guard and
   evaluation. Physical comparison costs can exceed this.
4. After confirmation take 32 new requests. Measure each
   distinct proposed family, plus the A,B family regardless
   of alarm or selection, under both control-first and
   reversed orders for the same requests. Randomize which
   runs first for each request, retaining the same permutation
   within an order pair. Require a strict majority (17 of 32)
   separately for every condition under each order. Recheck
   support and the confirmation decision by explicit deadline
   enumeration. Never replace a failed proposal. Shams measure
   alarms only. Execute four independent checks per version
   outside the decision budget on changed periods.

## Analysis fixed before the first period

Define a crossing as the following complete map. Use A and B
when both corresponding stage deadlines apply. When exactly
one does, keep just its own repair. When neither applies choose
one of A or B only. The third deadline cannot affect the map.
The **primary endpoint** on each changed period is issuing this
crossing through 500 basis points with the pooled pilot and
retaining it in **both** assessment orders to at least that
radius. Count each period, with zeros for early signals, missed
alarms, rejection and inadequate support. If an exact tie between
A and B is resolved differently this is still the same endpoint.
Record both conditional and unconditional counts, discordances,
observed call totals, and number of distinct index pairs with
positive results at any window and at least three windows.
Also report the nominal endpoint, any supported rule, raw pilot
and simple baselines, unsupported issues, sham signals, delay,
and recoveries by rank. No tuning or joint inference over them.

There is one one-sided test. Write D as treatment success minus
control success on a pair of periods. Under the null
E[D | past] at most zero for every next pair, the score

$$
L = \int_0^1 \prod_{i=1}^{112} (1+\lambda D_i)\,d\lambda
$$

has expectation at most 1. This follows by conditional expectation
for each fixed lambda, then integration of nonnegative products.
Report the exact rational integral and min(1,1/L) at the fixed
end. The 5% cutoff is L at least 20. Under a sharp no-effect
null for either possible period order, conditional on earlier
pairs, the fair assignment makes the expected signed difference
zero. Dependence across pairs or reuse of a project alone does
not violate that null. A carryover effect between the two periods
can change the estimand. The experiment measures the complete
paired comparison including any such effect. It cannot identify
an effect on arbitrary software installations or future runs.
This test is separate from the conditional guarantee on each
individual recommendation. Do not multiply their guarantees.

As a mechanistic diagnostic, use the A-first crossing fixed
without a pilot on **assessment** alone, whether or not there
was an eligible alarm. Check the necessary timing bound from
[balance](balance.md) on actual four-way timings in both
orders. Use both wall and thread time with clock-specific old
medians. Report totals both before and after conditioning on
alarm eligibility. These diagnostics never issue a decision.

## Results at the fixed stopping point

The [summary](../results/retained-index/study.json) covers all 112
paired comparisons and all 28 sham periods. **The primary test did
not reach its prespecified cutoff.** There were six treatment-only
successes, no control-only successes, no common successes and 106
double failures. The exact mixture is
$L=\int_0^1(1+\lambda)^6\,d\lambda=127/7=18.143$, below 20.
The corresponding bound is $7/127=0.05512$. We keep the planned
test, number of periods and five-point radius. This result does
not establish an effect at 5%. It also does not establish equivalence.

Four gains were in the 59 treatment-first pairs and two in the 53
control-first pairs. The four onset groups (0, 4, 8, 12) supplied
2, 2, 1, 1 gains out of 28 each. Only **five distinct index pairs**
contributed. None succeeded in three or more windows. The collected
periods do not constitute 112 different code changes.

### Where did the opportunities go?

There were timely alarms in all 112 periods on each side with
median delay eight matched requests, no early alarms and no alarms
in 28 shams. In every changed period the first two ranks covered
the intended stages. For this particular mechanism failures thus
came after detection and ranking.

|Deployment and procedure|Proposed|Reached confirmation|Issued|Held nominal|Held through 500 bp|Held issued endpoint|Primary shape at 500 bp|
|---|---:|---:|---:|---:|---:|---:|---:|
|Control, pooled Fixed|70|70|13|9|3|8|0|
|Control, pooled Switch|70|70|13|9|3|8|0|
|Control, pooled rule|70|70|16|11|3|10|0|
|Control, raw rule|69|69|11|6|3|5|0|
|Treatment, pooled Fixed|80|80|0|0|0|0|0|
|Treatment, pooled Switch|80|80|0|0|0|0|0|
|Treatment, pooled rule|80|80|14|14|6|12|6|
|Treatment, raw rule|76|76|12|12|5|10|5|

Each row has denominator 112. Held requires issuance and later
support in both orders at the specified width. The issued endpoint
can be smaller or larger than 500 bp. The last column additionally
requires the two-deadline crossing, which neither simpler strategy
can express. Compare strategies on **any** supported rule, not
only this structural endpoint. Pooled Fixed and Switch each tied
the pooled rule's three five-point successes on control periods.
For the pooled rule, any supported answer at five points had six
treatment-only and three control-only successes. At nominal limits
there were two common successes, 12 gains and nine losses.

On treatment, 69 pooled proposals had the crossing shape. Only 14
were issued. All 14 held at nominal limits. Eight were issued for
less than 500 bp. On control the corresponding counts were 15
proposed crossings, three issued, two held at nominal limits and
zero held through 500 bp. Examples from the [period audit](../results/retained-index/audit.jsonl.gz)
illustrate why a binary score is insufficient.

* Window index 3, index pair 1, treatment first. The alarm arrived
  at position 16 after eight pre-change requests. The confirmation
  radius was 1,010 bp and assessment allowed 1,162 and 1,202 bp.
  Control had no proposal.
* Window index 13, treatment. The confirmed 842 bp fell to 573
  and 833 bp. This counts for the primary endpoint but fails
  at the exact limit originally reported.
* Window index 100, treatment. Assessment reached 1,037 and
  1,014 bp, but the issued radius was zero. Later timings cannot
  retroactively qualify a report.

### Mechanism and cost

Fix the A-first crossing in advance and check only the two held
orders, bypassing the procedure. All changed periods were eligible
so the conditional counts equal the unconditional ones. Columns
count periods with support out of 112 or rows satisfying both
single-edit job tests out of 7,168 (32 requests by two orders
by 112 periods). W/R is the median of order-specific medians.

|Clock and condition|Median W/R|Nominal periods|500 bp periods|Nominal rows|500 bp rows|500 bp rows with W below R|
|---|---:|---:|---:|---:|---:|---:|
|Wall, control|1.016|16|11|1,375|931|911|
|Wall, treatment|0.710|71|55|4,485|3,882|3,840|
|Thread, control|1.016|16|11|1,391|947|930|
|Thread, treatment|0.711|74|56|4,516|3,905|3,870|

Every assessed crossing passed the necessary balance check.
The wall-clock increase from 11 to 55 periods describes what
the preset rule could cover on the assessment panels. **It is
not a count of recommendations.** Both clocks measure the same
executions. The procedure also has to find a rule and earn its
radius on a small sample under randomized order. The table
does not isolate a unique reason for lost opportunities.

There were 89,806 actual calls. Warmup, reference and monitoring
used 756, 4,032 and 7,554. Pilot and shared confirmations used
4,704 and 8,632. Independent guards and two-order assessment used
6,272 and 57,856. As a single policy the pooled rule would charge
5,992 control and 6,512 treatment calls after timely signals,
excluding guards and assessment. Each number equals 112 pilots
of 21 plus 52 times the number that reached confirmation. The
single-CPU trial took about 848 seconds on the measurement host.

The [protocol](https://github.com/wtnlwtnl/kernsight-repair/commit/09e8289a376973d546db1aa608c797d0c7e54922)
preceded these measurements. See the [trial](../scripts/retained_trial.py)
for the assignment and the [audit](../scripts/retained_study.py)
for replay from the stored integer clocks, comparison with explicit
enumeration and two exact evaluations of the mixture. From the
repository root use the research environment and run

~~~sh
python scripts/retained_study.py --out results/retained-index --verify
python -m pytest -q tests/test_retained_index.py
~~~
