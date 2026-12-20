# Does a published performance change detector lead to better fixes?

We specified this additional replay after seeing the historical
routine studies and the [Chinook experiment](catalog.md). The
[Sakila study](access-paths.md) is in progress, with the protocol
and schedule fixed and progress counters visible. We have not run
the new comparisons on any of these traces. This is a retrospective
software comparison. Keep all releases, including no alarms and
early alarms. Do not choose cutoffs after seeing results.

## Detectors

Use [Apache Otava](https://github.com/apache/otava), successor to
Hunter. Apply the actual change-point function from PyPI 0.8.1,
published 2026-12-08. It documents the split and merge algorithm of
[Fleming et al.](https://doi.org/10.1145/3578244.3583719).
The source of `otava.analysis.compute_change_points` uses a sliding
window of 50 and a split threshold of 0.01 followed by a significance
threshold of 0.001 and minimum magnitude zero under its defaults.
Use those defaults. We have checked the API on a toy step and
reviewed the source, including the definition of forward change.

At the arrival of each post-reference request, give the routine
the complete **available prefix** of elapsed time divided by the
corresponding expected duration. Use the same reference as the
existing monitor. Count as an alarm when the routine first returns
an upward change at or after the 16th reference call, i.e. with
at least 16 points to its left. Time of arrival determines eligibility.
Do not backdate the alarm or use the returned split as if it were
known at the time of the change. Run this separately on job latency
and on the job plus each stage. The latter triggers on any channel.
For a second, explicit effect-size check also require an upward mean
change greater than 5% among the returned points. This is a separate
filter after running the same defaults. Applying a batch tool to
successive prefixes and combining multiple metrics in this manner
are our adaptations. This is not a calibrated sequential p-value.

Compare a multivariate Bayesian detector using the hazard and
run-length test from the [BARO software](https://github.com/phamquiluan/baro/blob/main/baro/anomaly_detection.py).
Take the per-stage ratios, recompute min-max scaling on each
available prefix, map constant channels to zero, retain all states,
and register an alarm when consecutive posterior run-length modes
differ in absolute value by more than one at the newest observation.
Use the [existing Student-t update](../kernsight/bayes.py), prior
mean zero, unit scale, prior strength 1, degrees of freedom d+1 and
hazard 1/50. This implementation includes the latest posterior and
excludes an unused array position. It is an adaptation of the
detector, not an evaluation of the full microservice system.

Keep the original timing monitor and independently calibrated
combined CUSUM as internal baselines. On Sakila add the aligned
monitor, which alone at detection sees the query plans. Every
**ranker** on Sakila can use the plan information recorded through
its own first alarm. On historical routines, use the original
two-observation projection for all detectors.

## Same decision and assessment

Use the discovery set excluding the all-reversed triple group,
and both complete replications. The primary GSO endpoint counts
positively supported returns under the stage deadlines in each
336-release group. Also report job-only and control outcomes.
On Sakila use the 960 unshifted changes as primary and report
the other three groups separately. For the full comparison use
exactly the pilot, confirmation, application checks and completely
separate assessment panels in the respective range studies. No
retuning, selecting again, or comparison on traces where alternative
decisions cannot be assessed. In particular, omit Chinook and
DuckDB from this replay because only episodes with a timely original
alarm have the dense decision measurements. Report paired counts of
differences for the same downstream endpoint and state the cost
of evaluating the prefix-based detector. A change from the selected
software snapshot is not necessarily actionable, even when detected
correctly. All summaries condition on the original panel design.

## Software

Use an isolated CPython 3.12.14 environment for just the detection
module, with NumPy 2.2.6 and SciPy 1.16.3, single-threaded. Pin the
official Python wheel (SHA256
`605b4d1762f17290863ad7ba9cb79a7e6c980fe2c0d30437b7cec8eb0ea30460`).
No application server, notification or cloud database client is
required by the detection module. Archive the prefix decisions and
the identity of the exact arrays sent to the routine. Check all
downstream interventions independently using the archived arrays,
and rerun the official detector for source verification.

### Reproduction

The [worker](../scripts/otava_worker.py) runs the official wheel.
The [driver](../scripts/otava_trial.py) hashes each JSON array,
saves the eligible change points and verifies the matching trace.
The [analysis](../scripts/otava_study.py) computes the Bayesian
comparison and all downstream decisions offline. It uses the same
decision draws including the unusual ordering of the original
three-batch historical trial.

~~~bash
# In the project environment. Supply the recorded source of interest.
python scripts/otava_study.py --root results --out results/otava --source discovery --verify

# Optional, for explicit re-execution of Apache Otava
python -m venv .venv-detector
.venv-detector/bin/python -m pip install numpy==2.2.6 scipy==1.16.3
.venv-detector/bin/python -m pip install --only-binary=:all: --no-deps apache-otava==0.8.1
python scripts/otava_trial.py --python .venv-detector/bin/python --out results/otava --source discovery --verify-source
~~~

Use discovery, original and one for the historical runs. To
measure anew, remove the last two optional flags for output and
verification and use the default runs/otava output. The
[manifest](../manifests/otava.json) identifies the exact statistical
modules and the hash of the wheel used here. The official package
has additional integrations, which this isolated worker never uses.

### Historical routine results

Each entry counts early alarms, timely alarms and finally supported
actions at the original stage-constrained goal, out of 336 changed
releases. Only the third count also requires successful nomination,
confirmation and 11 assessment votes for each condition. See the
[records](../results/otava/) for job-only targets, no-change and
other controls, both magnitude filters and paired counts.

|Decision rule|Discovery|Repeat|One call|
|---|---:|---:|---:|
|Otava, any measured channel|121 / 214 / 140|110 / 220 / 162|122 / 211 / 136|
|Bayesian, stage ratios|29 / 300 / 199|36 / 291 / 211|30 / 293 / 178|
|Calibrated CUSUM|2 / 265 / 179|3 / 264 / 194|0 / 255 / 168|
|Two successive excesses|44 / 278 / 187|33 / 292 / 210|39 / 286 / 184|

The same analysis on the aggregate alone with Otava supported 104,
118 and 105 actions. Requiring an additional 5% forward change did
not change the counts of supported returns for either Otava rule.
The first possible changed observation sufficed for a median delay
of zero for both Otava on any channel and the Bayesian update.
Delays condition on a timely alarm. CUSUM had median delays of three
requests and the two-reading rule had one. The latter and Otava
differed in favor of the two-reading rule on 56 vs nine, 57 vs nine
and 53 vs five releases. The Bayesian rule recovered more verified
actions on two of three runs. Its own differences against the
two-reading rule were 24 vs 12, 18 vs 17 and nine vs 15.

On these 1,400 historical traces, including controls, the worker
called the change point function 111,464 times. Its measured loops
took about 97 seconds. This includes all successive prefixes through
the horizon even after an alarm. Repeated tests on noisy short jobs
give a batch detector many opportunities to signal early. Such
windowing is specific to our online comparison. It cannot establish
that the detector is inferior in its intended CI setting.

### Sakila

We used the same timestamp-free protocol on every trace of the
[second database study](access-paths.md), including all 128 shams.
The ranker, action space, pilot, **job-only** target and assessment
are shared. The aligned detector has extra plan information. The
prefix loop called the stock routine 162,127 times across 1,152
episodes, taking 139.3 seconds including calls after first alarms.

|First alarm on 960 unshifted changes|Early|No alarm|Timely|Median lag|Proposed|Returned|Supported|Decision calls|
|---|---:|---:|---:|---:|---:|---:|---:|---:|
|Otava, aggregate|151|376|433|0|312|257|249|24,104|
|Otava, any channel|569|12|379|0|239|203|199|19,515|
|Bayesian|56|49|855|0|557|480|471|45,137|
|Calibrated CUSUM|19|100|841|2|628|550|541|48,633|
|Two consecutive highs|115|75|770|1|570|502|494|44,323|
|Same plan loss and timing excess|0|99|861|1|650|568|558|50,081|

The additional 5% requirement left both Otava supported counts
unchanged. On hot changes, the six rows gave 14, 16, 33, 35, 35
and 37 supported decisions. Neither sham series led to any retained
action. Applying a batch procedure to a succession of correlated
prefixes, over six queries and their sum, affords many chances for a
premature alarm. Restarting a timing monitor at a known release and
requiring no timing alarm at all when the release is known each
matched all 558 supported decisions on the main cohort.

[Archive](../results/otava/paths.json) · [Trial implementation](../scripts/otava_trial.py)
