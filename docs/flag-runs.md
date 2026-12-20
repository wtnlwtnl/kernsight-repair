# When can an existing detector open a single repair trial?

## Question and design recorded before scoring the archive

[Shahedi et al., ASE 2026](https://doi.org/10.1145/3832783.3834426)
combine evidence from critical paths, resources and performance
archetypes. Their [author copy](https://arxiv.org/abs/2609.17179),
§§3.7 and 4, reports F1 of 0.867 on a classification task with
single-function injections in six C/C++ programs. That is useful
when reviewing individual executions. A service that acts once
has a different loss. One false alert can consume the only
investigation before the change arrives.

Can we start with the detector's **unchanged binary output**, use
a reference panel of ordinary predictions in place of fresh
old-build calls during monitoring, and still budget for an
[order-robust repair](order-range.md) after the first alarm?
We trade a design assumption about randomized pairs for an
assumption about stability of the healthy inputs. This trade can
be unsafe with drift. We do not replace the paired design.

We have seen the authors' paper results, the extraction code, the
header, a few example predictions, and the (program, input,
iteration, class) counts. We have not yet computed any grouped
alarm rates or delay statistics from these outputs. We have
the following procedure in mind before implementing it. This is
a secondary analysis of a published benchmark. No change times
or repairs are supplied by its authors.

## Frozen inputs and population

Use only [detection_results.csv](https://github.com/mooselab/performance-archetypes/blob/ed7fc95613f280be8988684882fd483b43b60487/results/rq2/detection_results.csv)
at that revision. SHA-256
`8ba346fdd14fd96a9615b5ebf1ac0052a206e2262e46f2206d28f541cc3d7a48`.
Keep the original `is_regression` and `detected` bits. Check
the reported F1 over all rows. Reduce to one record per
(program, class, input), keeping the first available iteration
by number. Use the last available iteration for sensitivity.
There are 847 healthy and 2,525 injected groups. Some healthy
OpenSSL inputs have fewer than three iterations. Injected
groups have only one. Identical numeric IDs across classes do
not establish pairing. We never use them as pairs.

For each program and each fixed prefix length h in
0, 6, 12, 18, 24, draw 24 reference inputs then h healthy inputs
from the healthy roster **without replacement**, in uniform order.
Independently draw 24−h ordered inputs without replacement from
the injection roster. This is a change in the input population.
The injections can concern different functions and different
slowdowns. They do not describe a single version or field incident.
The reference must be new to the frozen detector. No training on
the reference or filtering it by score.

Compute exact first-stop probabilities, averaged with equal weight
per program. Primary comparison at h=12. Count early (index ≤ h),
timely (h < index ≤ 24) and silent paths. Also count detection
in the first eight changed inputs, expected monitored inputs
until stop or 24, and per-program outcomes. Use h=24 to
illustrate the cost of running the individual classifier as an
alarm on healthy inputs. Results refer only to these sampling
laws. Give separate counts for contributions to pooled F1.

## Schedules to compare

1. Act on the first flag or require two consecutive flags.
2. Transfer the paired monitor's pattern directly, eight consecutive
   flags or ten in eleven. None of these three schedules has a
   general 5% guarantee under the present assumptions.
3. Use a table indexed by the number of reference flags c.
   Stop on d(c) consecutive flags **or** d(c)+2 in d(c)+3.
   A requirement longer than 24 cannot trigger. Require d to be
   nondecreasing. Make the delay vector lexicographically as small
   as possible starting at c=0, certifying at most 5% for every
   healthy prefix length and every total number of healthy flags
   on the reference and prefix. This is the main procedure.
4. Use the same calibration with consecutive flags only.
5. Calibrate the two patterns for the alarm alone. Also calculate
   the envelope if the subsequent repair risk were ignored at
   design but charged at use. As another control, charge the
   least expensive final band for every alarm, actually using
   its more demanding confirmation cutoffs in any application.
   These comparisons measure an opportunity to test a repair.
   The archive cannot establish the success of any repair.

## Loss budget

For any fixed h from 0 to 24, assume exchangeability of the
24+h healthy outputs. This is exact in the design above. After
h allow any suffix, even one chosen from the history. Require
a downstream probability of a false timing claim at most b(t)
conditional on all history and selection at a timely alarm t.
Take b from the [order and range proof](order-range-proof.md),
using the first band for alarms before 8. This just indexes a
pre-existing confirmation schedule, with no dependence on the
number of measurements used to select the proposal. Use fresh
randomized confirmations, including any required build and
behavior checks. Charge one for an early alarm, b(t) at a
timely alarm and zero for silence. The bound is per release.

For fixed c and healthy prefix, appending ones is worst since
the charge is nonincreasing. For a specified set of deadlines
on uninterrupted and singly interrupted blocks, firing exactly at
the first required crossing is the latest possible policy and
minimizes this envelope. This refers to guarantees for every
input word under the stated downstream budgets. It does not
optimize mean delay, or require that the downstream proof be tight.
Check all table entries with integer arithmetic and compare
to brute force on short horizons. Release the grouped counts
and complete price checks. Do not redistribute the source traces.

## Additional comparison from the envelopes, before applying to the archive

The initial calculation gives d=2,3,15 for c=0,1,2. Even
silencing counts above two, replacing 15 with 14 fails the
price check at h=9 and total K=2. We computed schedules with
d(0) forced to at least 3, 4 or 5, which move the jump to a
different count. Instead of choosing a floor from measured
performance we add a second, mathematically defined objective.

Let a(c) be the shortest feasible delay at c, allowing a
different nondecreasing schedule for each c. To achieve d at c
with the smallest envelope, set all earlier delays to d and all
later delays to 25. This gives a nondecreasing vector a of
individual optima. Choose the smallest integer L for which
min(25, a(c)+L) simultaneously passes the envelope. No schedule
can have smaller maximum additive loss relative to these optima.
At that L shorten delays lexicographically within their limits.
In the finite comparison silence is coded as 25, not a promise
to detect at input 25. Apply to the joint price and both
patterns, keeping the original joint schedule as primary.
Report how the worst additional wait differs. Also evaluate
the original scan using band 16 or 19 as the **minimum**
confirmation band at every stop to fill the gap between the
original and final calendars.

