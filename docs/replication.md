# Rechecking the role of the contract

This is a planned replication following [the alarm comparison](projection.md).
We know the outcome directions on the first mixed run and the linked
workloads. We have seen Brotli results. The six-process study is underway.
No new mixed measurements have been taken. The primary comparison is
the difference in held minimal outcomes between nominating above-limit
slots directly and nominating once on a pilot. The desired result must be
stated separately for the two targets, regardless of the observed signs.

## A reason to expect a difference

For a release whose slots do not affect each other's times, an unrestored
slot above its local limit on at least half the requests rules out **every**
successful action omitting that slot. This follows because the success
event for any such action is contained in the event that this slot is
healthy. The statement needs invariance of its unedited duration under
all changes elsewhere, or at least the same bound on its marginal
probability. An observation on two requests is insufficient to establish
it. A local failure need not prevent a job-level success. Accordingly we
expect the threshold strategy to fare relatively better under local limits.
We do not assume it must dominate a pilot on the new data.

## Instances and measurements

Reuse the [eight routines](function-replay.md) and the same triple and
orientation census, excluding the previous triple stress cases. This is a
measurement replication on the **same edits**, with new seeds and a second
call-count regime. Use seed 31562894 to shuffle all comparisons, assign slot
orders, draw the release index and generate all input and block seeds
independently from the first run. Every changed binding toggles. For each
of the 56 triples use all three single reversals and all three double
reversals. Also include one all-forward comparison and one no-change
control, starting at a uniformly drawn assignment. Cross this with two
profiles for 896 total episodes.

* The original profile uses the first study's workload counts. This is
  the primary replication, 336 main releases and 112 controls.
* The second profile uses one invocation per worker in every request.
  This removes adjustments for the different cost scales of these
  routines. Report it as a transfer to new load shares, separately.

Use three untimed warmup jobs, acquire through twelve requests after
deployment, and keep the original combined contract trigger and projected
ranking. Recheck using the 95th percentile combined CUSUM cutoff frozen on
the earlier 224 steady traces. No tuning on either new profile. Work per
reported call is constant. Use all first alarms, early stops and absences.

Run 30 randomized matched blocks for the alternative decisions and a
disjoint 20 for assessment. Observe masks 0 through 6, skipping the
triple which none can use. Rebuild the request for every invocation
of an arm and compare to the installed output. Include the controls and
abstentions. Assess independently at the two targets. Use the same
local limits and strict relative improvement as before. When the target
imposes individual limits, those limits cover all three slots. Include
the complete dense record. The policies are readouts on these trials.
There is no operational deployment in this replication.

## Policies to compare

All orders are by increasing size then projected priority. Use the same
strongest nested claim, inconclusive subset failures and level-two minimum
for retention as in [the protocol](grades.md). All policies have an
80-execution cap. The common monitor and the final assessment are excluded.

1. Run the three-request single pilot, then confirm one set. Use blocks
   5–30 for a singleton and blocks 8–10 and 21–30 for a pair, counting
   from one. Reproduce time-only (restoration without subset evidence)
   and matched-only alternatives. A restoration-only pair also gets
   26 fresh requests. These are the mixed study's exact schedules.
2. Direct threshold, direct first and direct substitution, then nested
   confirmation. For a direct nomination use the latest 30 or 18 blocks,
   depending on scope. Repeat direct threshold on the identical confirmation
   observations as its pilot counterpart as a nomination-only contrast.
3. Simultaneous corrected testing of every action, and additionally of
   only the sets within the **top two** slots. This is an important new
   comparator after observing that the first two slots nearly always
   included the reversals. Select among six or three sets with 10 of
   the first 11 or 14 of the first 18 blocks, respectively. The same
   0.05 conditional criterion applies. Also use a three-block pilot on
   the top two, then 26 for one slot or the last 16 blocks with
   a cutoff of **12** for a pair. No trials outside the shortlist are
   charged or consumed.
4. Compare two successive median decisions with no nominal error
   criterion. Use the original first 10 and last 10 on the top two.
   Score it on identical fresh assessment observations. Do not choose a
   revised strategy from these outcomes.

For each report counts of minimal, excessive, invalid, late, verified
exact, paired differences and the required observation budget. Include
strong assessment (17 and 3) and leave-one-edit-out counts. For the
first two designs report held rates by nominee size. Describe changes in
the winning action when the goal changes. Do not combine the two
profiles into a larger number of independent projects. Use one pinned
core and one BLAS thread. Log concurrent studies and timing costs.
Keep the first dataset regardless of whether these observations agree.
