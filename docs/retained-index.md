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
