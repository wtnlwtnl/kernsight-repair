# Detection, ranking and restoration on the same jobs

This prospective comparison precedes timing the [mixed releases](mixed.md).
The older 480-job traces stop at the original alarm and are censored for
other detectors. A second detector might otherwise have been able to
respond on a later request. The mixed protocol records through 12 changed
requests and draws all post-alarm batches independently of alarm time.
Work counts are constant after each switch. The trigger time of one rule
therefore does not determine the horizon or evidence for another.

### Independent calibration

Use every unordered triple of the eight routine changes. Draw four steady
traces on each, with 0, 1, 2 or 3 revisions at the optimized endpoint and
the remainder at base. Randomize order of triples, slots, selected revisions
and requests by seed 912350. Record three untimed warmup batches followed
by 40 observed jobs, with **no release**. None of these 224 records may
be reused for outcome estimates. Use the first 16 readings for reference,
as in the existing monitor. No policy may look ahead to the switch.

Use the maximum statistic over all channels and all 24 monitored times
per calibration run. The primary calibrated cutoff is the order statistic
at ceil(0.95 times (224+1)), indexed from one. Trigger on strict exceedance.
Also replay at 0.90 and 0.99. Report the original uncalibrated rules separately.
The calibration uses nuisance noise only. Coverage is not distribution free
under deployment shifts. The horizon length, processor and workload mix
can differ. No choices are tuned on mixed data. Calibration serves only
the alarm. The absolute health and paired performance targets stay fixed.

### Methods

At each reading divide each duration by its current recorded count times
its warm per-call median. The aggregate ratio divides total latency by
the sum of those expected durations. For the statistical charts center each
channel's log ratio by its warm median, scale by max(log(1.05),1.4826 MAD)
and start monitoring at index 16. Use one-sided slowdown statistics.

| Rule | Statistic per channel |
|---|---|
| Point | Standardized log ratio |
| EWMA | Exponential moving average with weight 0.3, starting at zero |
| CUSUM | Maximum of zero and previous score plus the standardized reading minus 0.5 |
| Scan | Maximum over all post-warm suffixes of their positive standardized sum divided by the square root of suffix length |
| Two | Minimum standardized log ratio over the last two post-warm readings |
| Contract | Minimum of two consecutive raw ratios divided by the existing robust threshold for that channel |

The scan is the square root of the one-sided generalized likelihood-ratio
statistic for a Gaussian mean increase with known baseline parameters, using
warm plug-in estimates. See [Romano et al., JMLR 2023, Section 2](https://www.jmlr.org/papers/v24/21-1230.html).
The implementation enumerates suffixes exactly on these short streams. It
does not implement the functional pruning algorithm or claim its runtime.
Use the aggregate alone or the maximum of all four channels. The two-reading
rules need two monitored observations. Contract with a fixed threshold of one
must reproduce both original clocks exactly, including ties and early alarms.

For the primary comparison, keep the projected ranking and matched joint
test fixed across alarm choices. Compare rankings on the **same fixed**
combined first alarm with time, unadjusted excess over warm median, stable
contrast and projected work from the existing job study, plus last per-call
ratio and last load-adjusted excess. Ranks need only observations through
the alarm. A pre-release alarm consumes the opportunity. Check each ordered
shortlist on only its permitted matched arms, with the primary health contract,
using the first and third ten-block batches. Do not consult the 20-block
assessment until all decisions are made. At the same alert, count if any
feasible choice among all six bounded actions is present in the shortlist.

Report timely and premature alarms, delay, first rank, both-worker coverage,
eligible opportunities, minimal and exact restorations, false action and
required executions on the 336 primary trials, on each control and on
out-of-budget releases. Include leave-one-change-out ranges for the primary
contrasts. Do not equate an early valid alert on higher unmetered demand
with a defect in the code. An all-forward release can change timing and
therefore alarm, even when a restoration is unwarranted.

## Results at the 95th-percentile cutoff

[Calibration](../results/monitors/calibration.json) and [all comparisons](../results/monitors/monitors.json).
These results hold the older two-stage 9/10 joint policy fixed. A timely
alarm here is the first alert after the change during the recorded stream.
A delay of one is the second changed observation.

|Inputs and rule|Early / 336|Timely / 336|Median delay when timely|Minimal / 336|Control alarms after switch / 168|
|---|---:|---:|---:|---:|---:|
|Total, fixed contract|33|133|1|55|4|
|All, fixed contract|44|278|1|116|24|
|Total, calibrated CUSUM|1|108|3|33|2|
|All, calibrated CUSUM|2|265|3|110|17|
|All, calibrated contract|2|257|1|110|11|

Only 2 of 336 primary cases stopped prematurely with the calibrated
combined contract rule, compared with 44 for the fixed cutoff. That
change lost 21 timely triggers. CUSUM recovered eight of these in
aggregate at the cost of more delay. The ranking ablation also
matters. On the fixed combined clock, projection, recent excess,
adjusted excess, ratio and contrast each gave 116 minimal actions.
Raw elapsed time gave 107. Choosing the top two slots can hide useful
lower-ranked changes, but ranking more accurately did not distinguish
most methods here.
