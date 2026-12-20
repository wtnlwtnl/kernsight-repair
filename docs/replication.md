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

## Results on the new measurements

[All decisions by policy and profile](../results/replication/).
[First measurements](../results/mixed/policies-discovery.json).
All columns count releases out of 336. The fixed combined detector
registered 292 timely and 33 premature first alarms on the new original
profile. Respective numbers with one call were 286 and 39. A new
release lost its chance on an early or missing alarm. No pilot action
was retained on any of the 112 controls per new profile.

For this prespecified comparison count a decision as empirically
minimal if the output agrees on the 20 assessment requests, more than
ten requests hit and no proper subset qualifies. A tied subset does
not qualify. The [stricter range assessment](ranges.md) requires
eleven actual valid misses by each subset, which gives slightly
different counts. Entries give **minimal / excessive / late**.
No retained action in these rows had incompatible output.

|Rule|Original repetitions, stages|Original repetitions, job|One call, stages|One call, job|
|---|---:|---:|---:|---:|
|Threshold|218 / 0 / 3|161 / 2 / 2|186 / 1 / 5|132 / 2 / 1|
|Threshold, same test rows as pilot|212 / 0 / 2|159 / 2 / 2|184 / 0 / 3|129 / 1 / 1|
|Pilot|211 / 0 / 1|258 / 1 / 3|184 / 0 / 2|213 / 0 / 3|
|Pilot, restoration test only|223 / 5 / 1|261 / 3 / 3|193 / 2 / 3|220 / 8 / 3|
|Pilot, joint witnesses|208 / 0 / 1|255 / 1 / 3|179 / 0 / 2|213 / 0 / 3|
|Simultaneous top two|216 / 0 / 1|251 / 0 / 2|187 / 0 / 4|213 / 3 / 2|
|Simultaneous top three|190 / 0 / 0|238 / 0 / 0|142 / 0 / 1|188 / 0 / 0|
|Median|238 / 2 / 9|263 / 4 / 5|212 / 2 / 12|234 / 7 / 7|

Under stage limits the direct threshold rule succeeded where the pilot
did not on 15 versus 8 reverse disagreements, then 14 versus 12.
Under the job limit the same comparisons were 4 versus 101 and 7
versus 88. Reversing the advantage cost little when every stage
mattered. Using identical test rows reduced the direct advantage
under stage limits to one and zero. Omitting every release involving
one specified edit in turn left a threshold minus pilot difference
of 0 to 8 and 0 to 2 under stage constraints, compared to −65 to −55
and −58 to −45 with the overall goal. This comparison does not
identify a uniformly superior proposal rule.

The stronger 17-vote threshold favored direct threshold over pilot
by two under stage limits in the first replication. It favored the
pilot by five in the second. Exact top-two and pilot comparisons,
controls and cases classified as unresolved at this stricter
threshold are in the files above. Counts of minimal actions describe
a particular finite assessment batch. The three runs use the same
eight edits. They do not provide observations on additional projects.

~~~bash
for source in discovery original one
do
    python scripts/replication_study.py --source "$source" --root results --verify
done
~~~

## A common endpoint including subset ties

The [harmonized comparison](../scripts/support_study.py) applies the
stricter majority requirement of the range study to **every** recorded
decision policy on the three routine sets. This analysis follows all
three sets of outcomes. In addition to requiring a majority of hits,
a valid miss must occur on at least 11 of the 20 assessment requests
for each nonempty proper subset. The denominator includes early alarms
and abstentions. There is one proposal per rule. No confirmation data
are changed. Read the entries as supported and retained without
support, in that order, among 336 releases per cell.

|Decision rule|Discovery, stages|Repeat, stages|One call, stages|Discovery, job|Repeat, job|One call, job|
|---|---:|---:|---:|---:|---:|---:|
|Pilot with separate votes|187 / 3|210 / 2|184 / 2|234 / 1|258 / 4|213 / 3|
|Pilot, restoration only|198 / 12|222 / 7|193 / 5|237 / 7|261 / 6|218 / 13|
|Direct threshold|199 / 4|218 / 3|186 / 6|145 / 1|161 / 4|132 / 3|
|Direct, same confirmation draws|196 / 4|211 / 3|184 / 3|144 / 0|159 / 4|129 / 2|
|Simultaneous, top two|184 / 5|216 / 1|187 / 4|236 / 1|251 / 2|213 / 5|
|Simultaneous, top three|145 / 4|190 / 0|142 / 1|210 / 0|238 / 0|188 / 0|
|Twice by medians|221 / 17|237 / 12|212 / 14|248 / 8|263 / 9|233 / 15|

For example, assigning one unit of value to a supported action and
charging a common cost for each unsupported return puts the discovery
stage comparison of medians and the pilot at break-even when that cost
is (221−187)/(17−3) = 2.43 units. The analogous values for the repeats
are 2.70 and 2.33. This exploratory trade-off treats abstention as zero
and ignores measurement cost. It is not a deployment utility model.
The median rule can be attractive if acting without support is cheap.

The [counts](../results/ranges/policies.json) also give the paired
discordances for each policy against the pilot, the effect of
omitting each change and an arithmetic check of the
[grouped schedule](grouping.md) on the fixed arrays.
The latter groups apply only during confirmation. Changing measurement
order is a different experiment. Under stage limits, fixed groups
of eight would need 17,622, 19,308 and 17,878 calls, including
screening. They reach the identical mathematical decisions in these
tables. Their corresponding one-request schedules use 16,715,
18,358 and 16,910 calls.

~~~bash
python scripts/support_study.py --verify
~~~
