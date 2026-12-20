# If neither version is slow, does a request interrupt the evidence?

## Scope fixed before comparing the new detector

The [serial rule](serial.md) observes at most 24 matched pairs.
It counts the live version winning a comparison of excessive pressure
as one and everything else as zero. A long run of ones can be
interrupted either by the old version being worse or by both being
comfortably on time. Should these count the same way?

We know the previous image, workload and shadow outcomes. We have
seen partial progress on the still-running package experiments.
We have tested risk recursions on mathematical models, including
several different calendars, but have not scored this alarm on
the measured histories. Keep all previous conclusions and their
procedures unchanged. This is an additional method and an
exploratory reanalysis with reuse of data. No selection by
highest reported count.

## Observations and assumptions

Let L and O be the two pressures on the same request, defined in
[the paired experiment](shadow.md). Outcomes are ternary.

* A plus means L is strictly larger than both 1 and O.
* A minus means O is strictly larger than both 1 and L.
* An idle observation is everything else, including ties.

All calls are charged. An invalid response still vetoes. At each
unchanged position, conditional on the entire past, assume a plus
is no more probable than a minus. Invariance of the two slot times
to a fresh fair assignment suffices. The masses of idle observations
can depend arbitrarily on the past. Merely assuming a plus probability
at most half is **insufficient** for deleting idle observations.
Post-change outcomes can be arbitrary. As before, the unchanged
prefix length m is fixed but unknown (0 through 24).

## Procedure

Retain the original binary alarm (only a plus counts). In parallel
apply the same condition on the informative subsequence, dropping
idle observations. Each scan crosses on eight pluses in a row or
at least ten in the last eleven. Remember the first crossing in
each, counting from the start in **calendar requests**.

1. A binary alarm always stops immediately.
2. A subsequence crossing stops immediately except at positions
   14, 15, 22 or 23. At 14 or 15 remember the crossing until
   position 16. At 22 or 23 remember it until 24. A binary alarm
   before the appointed position still takes precedence.
3. On a binary alarm keep the original selection inputs. If the
   subsequence alone triggers, use its two most recent plus
   observations at the crossing to rank the changes. Use the same
   three-input pilot. Charge confirmation according to the **actual**
   first signal. Use one of the original serial, range or preferred
   procedures, fixed before confirmation. Always use new pilot and
   confirmation requests. Never issue a second alert.

The new signal is no later than the binary signal on the same
history, path by path. It can also come **too early** and consume
the opportunity. The burden of measuring old versions and unhelpful
requests remains. A constructive example suggests a risk over 5% if
we drop idle observations without the postponements. The revised
calendar is predicted to retain the earlier guarantee. Check by
two finite algorithms and construct the bad order tree using
valid single- and two-edit durations.

## Planned empirical comparisons

1. On the full matched histories of the 120 linked native image
   mixtures in [the latest image trial](serial-images.md), compare
   the binary alarm, immediate subsequence alarm and revised alarm.
   Count early, timely and silent cases, actual calls charged, input
   delay and paired advances and losses. Show all three control groups.
   A secondary comparison uses the complete histories of the
   [paired workload experiment](shadow.md). Keep overlapping
   change groups and repetitions separate.
2. Include all eligible [downstream package](serial-packages.md)
   recordings after the runs finish. Analyze the [RubyGems](gems.md)
   comparison separately. For each partially recorded history a
   procedure that lacks its necessary input must be marked censored.
   Never extend a prefix with invented times. Score only alarms
   where a new pilot or confirmation would have been required.
3. Do not assign the old proposal to an earlier signal. Report
   unchanged decisions separately. If the native comparison yields
   any different alarms, prepare a new physical trial for the whole
   180-setting panel. Fix the protocol and seeds before that run and
   distinguish new transfers from replay comparisons.
4. As a diagnostic report exact detection probabilities on intermittent
   changes, varying the probabilities of plus, minus and idle for a
   12-request post-change period. Include the all-informative device,
   a mix of quiet and slow calls and a case with contrary evidence.
   Count early signals even when no repair would be recommended.
   The primary theoretical comparison is the 5% probability of any
   early alarm or any false timing assertion on a single release.

## Alarm reanalysis

The comparisons use only periods that were actually observed.
Old decision counts are left intact. A timely observation with
the same time takes the original branch and consumes the same
inputs. An advance is never used to claim a new repair.

|Panel and rule|Early|Timely|Silent|Median delay|Calls|
|---|---:|---:|---:|---:|---:|
|Native, binary|0|115|5|8|5,884|
|Native, immediate|0|115|5|8|5,768|
|Native, revised|0|115|5|8|5,786|
|GSO, binary|0|293|43|8|16,558|
|GSO, immediate|0|299|37|8|16,240|
|GSO, revised|0|298|38|8|16,262|

* Native denotes 120 mixtures. The revised alarm advanced
  30 and left 85 timely decisions unchanged. Of 20 fully
  reversed controls all were timely, with six advances.
  All 20 forward controls were silent. The immediate and
  revised rules added one alarm on 20 shams at position 18
  (setting 130). Its prefix is `+.+.+-..++..+++.++`. There
  are ten plus signs in the last eleven informative positions.
  Ignoring quiet readings can have a cost even on real timers.
* GSO compares 336 mixtures. The earlier study used eight
  consecutive positive votes. The binary comparator in this
  table also allows ten of eleven. Each GSO history ended
  after **12** changed inputs, at m+12. Through that prespecified
  horizon the revised rule advanced 74 of the binary detections,
  left 219 unchanged and gained five. All five gains involved a
  single reversal. The two other groups of 56 (forward and
  sham) had no alarms on any rule. For the separate question
  about the full 24 inputs the archive marks 38 binary and
  34 revised outcomes censored among mixtures. Four of the
  five observed gains have unknown binary status by 24.
* Calls sum the 16 reference executions and twice each
  monitored request through the applicable signal or end.
  These are per-rule costs, not additional measurements.
  The [new physical trial](neutral-images.md) is separate.

For [the proof and counterexample](neutral-proof.md) the
two programs work without timing records. To recompute
the measured comparisons from the archives run

~~~sh
python scripts/neutral_study.py --cohort serial-images --verify
python scripts/neutral_study.py --cohort shadow --verify
~~~
