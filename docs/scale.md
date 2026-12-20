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
