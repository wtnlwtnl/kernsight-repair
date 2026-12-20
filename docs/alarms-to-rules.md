# Does an alarm ultimately yield a reusable repair?

## Why add another detector?

The original [detector comparison](otava.md) changed the alarm
while retaining the same job or stage goal. On the three routine
runs, Bayesian detection gained 12 supported actions then one,
then lost six against two high readings. On Sakila we also know
the results of using query plans in a job-only comparison.
All of the original [complete-rule](deadlines.md) results for
the default detectors are known. These observations raise two
questions. Does the comparison change if a decision must be
usable under **every** choice of local deadlines? Can shifts in
the correlation of stage times reveal more useful changes than
the individual timing channels? This is an exploratory comparison
on recorded traces. No new measurements of the programs, no tuning
of the main procedure and no pooling of the three series.

## Correlation scores

We adapt the two metrics in Deng et al., [CIKM 2025](https://doi.org/10.1145/3746252.3761021)
from [Section 3 of the authors' paper](https://arxiv.org/abs/2407.09698).
They study online detection, including joint distribution changes.
The following choices account for our shorter streams and known
reference. Neither the software nor the calibration and downstream
evaluation is attributed to the original authors.

* Use stage durations divided by the expected durations from the
  first 16 observations. No extra total channel. Form the Pearson
  correlation matrix on each successive window, stride one. Use
  centered columns normalized to unit Euclidean norm. Give a
  constant channel zero correlation with other channels and
  set the diagonal to one. Mix the matrix with the identity at
  weight 1e-8 to ensure a positive definite input. Track constant
  columns and the number of windows.
* The primary adaptation uses a window of **10** and log-Cholesky
  distance. Also report log-Euclidean distance at 10 and both
  metrics at 20. Twenty is the paper's microservice window. With a
  reference of 16 it cannot provide a full window by monitoring time.
  Represent a correlation matrix by the strict lower triangle and
  logged diagonal of its Cholesky factor or by the full symmetric
  matrix logarithm. Use Euclidean distance between these coordinates.
  For log-Euclidean distance keep both halves of the matrix.
* Take the arithmetic mean of all **prior** coordinates as center.
  Score a new point by its distance from this center minus the
  maximum distance of any prior point from that same center. Update
  the sum by adding this score and flooring at zero. Use existing
  windows in the reference as history, start the sum at zero after
  the reference, and require at least one prior window. Charge an
  alarm at the **right endpoint** of the first eligible window with
  a sum strictly above threshold.
* Compute a separate threshold for each variation. Use the maximum
  post-reference statistic on each of the 224 original in-control
  streams (routine runs), or 256 stable traces (Sakila). Use order
  statistic ceil(0.95 times (number of traces + 1)). Never use
  held-out outcomes or change locations to select a parameter.
  This empirically calibrates a horizon of 24 future observations.
  The control distribution need not match that of later episodes.

## Frozen comparison

Use exactly the 1,400 routine and 1,152 Sakila records from the
earlier change-point experiment. Include all 336, 336, 336 and
960 main changes and the other groups separately. Verify each
record against the original observed-channel digest. Reconstruct
stock Otava on the observed prefixes from its archived results,
the prefix Bayesian adaptation, calibrated CUSUM and two successive
excesses. Include the extra plan information on Sakila. For each,
take the first alarm only. An early or missing alarm scores zero.

At each timely alarm, recompute rank from that prefix. Keep the
projection on routine jobs and the plan-based ranking on Sakila.
Use the exact [three-request pilot and complete rule](deadlines.md),
same choices, horizon, held requests and vetoes. Always start with
all stage deadlines. The primary count is supported complete answers
at nominal numbers. Report alarm, nomination, complete issuance,
support, comparisons with fixed and one switch on the same pilots,
and paired differences from the study's original detector. Include
a ranking contrast with duration alone and schema order at the
original trigger on Sakila. Do not pick the detector giving the most
answers as part of the method. A replay charges calls read from
a fixed measurement panel. It cannot reproduce changes in measured
latency due to executing a different set of variants.

These detectors address different kinds of change. A change to a
mean can be invisible to a steady correlation matrix. Conversely,
a shift in correlation alone need not justify any rollback. Check
both with deterministic signals and verify invariance to a
replacement of all observations after a given prefix. No claim
about all change-point problems follows.
## What changes at the final decision?

A cell below counts **complete decisions with independent support at
the nominal requirements**. Every method must answer all eight
deadline choices on routine changes or all 64 on Sakila. All pilot
and confirmation methods use the same starting requirements.
Every denominator includes the releases missed by the detector.

|Alarm or alternative|Discovery, 336|Repeat, 336|One call, 336|Sakila, 960|
|---|---:|---:|---:|---:|
|Otava, total|85|101|88|10|
|Otava, any|114|136|114|12|
|Bayesian|166|180|151|25|
|CUSUM|147|165|139|33|
|Two consecutive highs|156|179|152|31|
|Log-Cholesky, 10|89|115|90|28|
|Log-Euclidean, 10|94|120|94|29|
|Log-Cholesky, 20|100|120|95|26|
|Log-Euclidean, 20|90|111|86|28|
|Plan loss and two highs|–|–|–|37|
|Same plan alarm, rank by projected time|–|–|–|26|
|Same plan alarm, rank by schema order|–|–|–|21|

**Fewer early alarms can come with many more silent traces.**
The primary correlation adaptation signaled prematurely on 3, 8,
7 and 31 changes. It was silent on 171, 158, 170 and 87.
On timely signals its median lag was zero in all four groups.
All four correlation settings had exactly 10 of 224 or 11 of 256
maxima strictly above their respective calibration cutoffs.
No window had a constant channel. The historical records use a
small set of discrete code changes with strong individual time
effects. The covariance structure is a different target. The
experiment cannot rule out useful correlation-only alarms elsewhere.

**The earlier result on the Bayesian detector becomes smaller at the
new endpoint.** Among the three runs, Discovery gained 20 and lost
ten complete decisions relative to two highs. The repeat gained
15 and lost 14. With one call it gained eight and lost nine. The
number of supported complete decisions on Discovery was 166 of 170
issued, paying 19,508 calls on the full required schedule, against
156 of 159 for two highs paying 18,214. The primary correlation
adaptation issued 91 and supported 89 in 10,422 calls. A missed
episode saves all decision calls but cannot deliver a repair.

**The endpoint matters for diagnosis too.** In Sakila, persistent
plan loss with timing excess gained 64 job-only decisions in the
[previous comparison](access-paths.md), and only six complete
decisions here, with no losses in either contrast. The complete
reports cost 24,529 versus 21,786 calls before pruning. With
the same plan alarm, assigning the excess to the query rather
than the lost index lost eleven of the 37 complete decisions.
Ranking by schema order lost 16. Neither gained any. Many of
the 558 supported job-only actions cease to suffice with separate
stage limits. A correct alarm alone cannot fix that. All routine
controls and both Sakila sham populations had zero supported
complete decisions for every detector.

### Verification

[Records](../results/alarm-rules/) include first positions,
rankings, selected repairs, timing and behavioral verdicts,
and paired results for each deployment. The analysis independently
computes complete support by explicit assignment and by the
compressed boundary test. It checks all common alarm counts against
the original detector study and all routine anchor counts against
the earlier stage assessment. These counts charge full decision
schedules, unlike the pruned fixed-range costs in the other table.

~~~bash
python -m pytest tests/test_correlation.py
python scripts/alarm_rules.py --out results/alarm-rules --verify
~~~

The initial replay took 104 seconds on one assigned CPU, including
input validation, with peak individual process memory of 223 MiB.
The [streaming implementation](../kernsight/correlation.py) also
works independently of our datasets. Supply one vector of channel
ratios per arrival and a cutoff from a separate calibration set.
The exact statistic rescans its history and is intended for short
episodes.

~~~python
from kernsight.correlation import Online, cutoff

threshold = cutoff(steady_maxima, percentile=95)
alarm = Online(window=10, method="cholesky", warm=16).first(rows, threshold)
~~~
