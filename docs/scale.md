# Would a 5% change justify the same action?

## Freeze

We know the records of all three mixed routine runs, the seed
panels, the published issue descriptions including the direction
and approximate size of the ctypes regression, and the [MongoDB
sensitivity](mongo.md). The [CPython](language.md) and
[SQLite](dbregress.md) protocols are fixed, their source builds
are in progress, and some build failures are known. Neither
experiment has begun timed requests. This analysis is secondary.
Preserve all primary outcomes and keep the different scales
separate. It is not a validation against the original production
incidents.

## Why separate detection and repair?

A program that is 25% slower than the reference saves exactly 20%
on returning to that reference. The strict savings condition then
fails. If the alert of interest were a 5% slowdown, requiring a
5% saving would still reject the exact reversal at that boundary.
Define a slowdown scale $d$ and couple its values as follows.

* A job signal must be above $1+d$ times the reference and a
  stage signal above $1+2d$, retaining the original four scaled
  deviations if stricter. Use 16 warm observations and the first
  run of two highs on the same channel. Charge early signals.
* The job recovery must save **strictly more** than $d/(1+d)$ on
  the installed time. Every protected stage and the job must take
  at most $1+2d$ times their references. Keep every subset of
  local requirements. Set no output tolerance. An invalid output
  cannot serve as a valid miss.

Use only $d=1/4$ and $d=1/20$. The latter gives 1.05 and 1.10
for the two floors, strict savings over 1/21 and limits at 1.10.
It relaxes the savings requirement and tightens both ceilings.
It does not uniformly relax or strengthen the predicate.

## Design

Cross the two alarm scales with the two recovery scales on
every recorded trajectory. This is possible because the dense
designs collect the same independent pilot and assessment rows
even in the absence of an alarm. Do not use adaptive trials
that never measured an alternative after silence. Recompute
rank at each first alarm with the original formula on routines.
Retain source order on the issue-driven trials. Keep the same
timing observations, pilot budgets, order, choices, voting
horizons, invalidity and vetoes as at the original target.
No use of the assessment results to choose an action or scale.
Check the original scale against the archived decisions.

1. Include all three historical routine runs and their respective
   control and reversal groups. Report the 336 mixed transitions
   in each run separately. Other groups are diagnostics. They
   include changed loads and changes in the favorable direction.
2. Include all 12 SQL cases and both CPython issues, separately
   by workload mode. The tarfile measurements share one issue
   across many inputs. Record both the transition and unchanged
   signals in each case, keeping failures in the denominator.
   Do not use later source tests to select interventions. Check
   the tests separately before interpreting a timing result.
3. At each setting count early, missing and timely signals,
   pilot nominations, issued and independently supported
   all-stage and complete decisions. Also count supported fixed
   decisions for a direct comparison and gains and losses of
   complete rules relative to the primary scale. Report whether
   differences are associated with the trigger or with the
   recovery target. On an unchanged monitoring-only stream report
   only the alarm. Do not imply a repair after a sham alarm.

These are paired sensitivity comparisons, with no picking the
better result per trajectory. A signal on a small transient can
consume the only chance to act. The experiments contain neither a
calibrated model of production noise nor power to estimate a
population of small effects.

## Primary replay

We rechecked the first signal, ranking, selected action, labels,
cost, issued and held verdicts on every original routine trajectory.
The [summary](../results/scale/routines.json) keeps 1,400 trajectories
including controls. In the table each column counts supported
complete decisions among the same 336 mixed releases per run.
The factors in the first two columns are slowdown percentages.

|Alarm|Recovery|Discovery|Repeat|One call|
|---:|---:|---:|---:|---:|
|25|25|156|179|152|
|5|25|147|167|143|
|25|5|89|112|86|
|5|5|85|109|79|

At the smaller scale for both components, the numbers of gains and
losses relative to the original settings were 18 and 89, 27 and 97,
and 18 and 91. Early alarms rose from 44, 33 and 39 to 69, 53 and
59. Changing the recovery target had more effect here. The two
sham groups of 56 had no supported decisions in any setting. At
the new alarm threshold they had 19 and 20 signals in total,
compared with 11 and 13 originally. The cost of false starts remains.

~~~sh
python scripts/scale_study.py --panel routines --out results/scale --verify
python -m pytest tests/test_scales.py tests/test_scale_study.py
~~~

## Additional decomposition

After seeing the first four routine results, we suspect the tighter
absolute limits account for much of the decrease. Run a further
paired diagnostic on the same records, keeping the original first
alarm and ranking fixed. Cross the two maximum ratios (1.50 and 1.10)
with both required savings (strictly over 1/5 and strictly over 1/21).
The two diagonals must reproduce the preceding decisions. Separate
a loss of pilot nominees from failure to confirm and disagreement
during assessment. Keep every case. Apply the same grid to the SQL
and CPython records, whose builds are still running and which have
no timing results yet. Do not choose the best requirement per case.
A gain does not establish that users accept a smaller saving.

### Routine decomposition

In this second grid a key in [the archive](../results/scale-parts/routines.json)
means ceiling scale / saving scale. Alarm scale stays at 25.
Each table cell gives nominees, issued complete rules and supported
complete rules in that order, per 336 cases.

|Limits|Saving|Discovery|Repeat|One call|
|---|---|---:|---:|---:|
|1.50|>1/5|238, 159, 156|265, 183, 179|241, 155, 152|
|1.50|>1/21|254, 177, 173|275, 200, 198|260, 180, 178|
|1.10|>1/5|171, 87, 82|187, 103, 101|178, 83, 76|
|1.10|>1/21|184, 94, 89|197, 115, 112|194, 94, 86|

Changing only the saving added 17, 19 and 26 supported rules
on balance. Tightening only the ceilings cost 74, 78 and 76.
In that comparison, between 63 and 78 fewer cases even reached
confirmation. The last assessment accounts for at most seven
lost returns in any cell. The diagonal cases were verified against
the first grid, including proposals and rejections. These are the
same jobs at different requirements, not new observations.

~~~sh
python scripts/scale_study.py --panel routines --parts --out results/scale-parts --verify
~~~

### Separate stress group

The first-alarm alignment used for the primary grid omits 56
all-reversed Discovery triples, beyond the two-edit budget. To
cover the full census, use their archived measurements directly,
without modifying the 1,400 other trajectories. Recompute the
original first-alarm decision with the old procedure for parity.
Count them separately in [both](../results/scale/stress.json)
[grids](../results/scale-parts/stress.json). Of 56, 44 triggered
in time at the original scale and one produced a proposal.
No action confirmed on these triples in any setting. We retain
the failures. The protocol here excludes triple actions even
though timings for those actions exist.

~~~sh
python scripts/scale_study.py --panel stress --out results/scale --verify
python scripts/scale_study.py --panel stress --parts --out results/scale-parts --verify
~~~
