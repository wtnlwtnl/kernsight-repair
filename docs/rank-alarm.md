# Does protecting the first alarm help the final repair?

## Design and motivation

In [the local timing comparison](lab-cost.md), eight of 12 blocks
gave different live answers. Every disagreement involved at least
one early signal. We know the past results of the broader
[detector comparison](alarms-to-rules.md) and its
[BIPeC extension](bipec.md). Keep those results. In particular,
do not treat the following reanalysis as an independent comparison
on untouched workloads.

A single extreme reading in the reference can obscure the change.
Allow one earlier extreme for a longer sequence of high ranks.
Aim to bound the probability of *any* signal under an unchanged
exchangeable stream during a short monitoring period, across all
stages and the total. Then measure its cost in missed opportunities,
delay and supported decisions. We derived an overlap correction
on paper. No measurements of this detector have yet been made.

The setting is related to [Human et al., 2025, Sections 2 and 3](https://doi.org/10.1007/s13370-025-01292-y).
Their precedence charts compare order statistics from sequential
samples to estimated Phase I limits and use runs to improve
sensitivity. Our reference for the rank test grows up to the start
of each candidate suffix. The windows overlap. We also require
a practically large change on the same channel. [Huang and
Veeravalli, 2026, Section 4](https://arxiv.org/abs/2511.12803)
bound false alarms over a finite horizon and study latency, including
unknown sub-Gaussian means. Their distribution, change-size and
delay analysis is different. Here we assume no temporal trend or
ordering effect under the null, give no detection delay guarantee
and ask whether a proposed intervention is supported afterward.
Order statistics, precedence charts and monitoring over a finite
horizon all predate this work.

## Frozen rule

Use the existing 16 warm requests, at most 24 later observations,
raw time for each stage and for the serial total. At each time,
consider only suffixes lying wholly after the warm period. In one
channel let A mean that the last three strictly exceed every value
before them. Let B mean that the last four strictly exceed the
second largest value before them. For four or fewer channels
including the total, accept either pattern. For five or six
channels use A. For seven or eight use B. For larger systems use
the shortest strict run of length at least four for which the
sum bound below across all channels is at most 5%. Use no
calibration records. This is a fixed 40-request design. It is
not an infinite-horizon guarantee.

The primary alarm also requires that the *last two* ratios exceed
the exact two-high threshold on that same channel. Keep monitoring
if the rank or threshold check alone succeeds. Make no attempt
to skip a first qualifying alarm. No reference to the switch time
is allowed in computation. A volume increase can raise raw times,
and an exchangeable null is implausible in the presence of
autocorrelation and changing loads.

## Counting before evaluation

With t prior observations, use 1 / C(t+3,3) for A and
5 / C(t+4,4) for B under continuous exchangeable order.
For each B window, both length-three windows inside it are
potential A signals. Conditional on B, the positions of the four
suffix values and the one prior maximum among the top five are
uniform. The probabilities of the two A patterns and both are
1/4, 1/10 and 1/20. Charge at most 7/10 of each B probability
in addition to the sum for A. Dropping the size gate can only
add signals. For a strict window of length w, sum 1 / C(t+w,w)
over t from 16 through 40−w. Use a union bound across channels.
No independence across channels is required. Strict comparisons
are contained in the event obtained after independent random
tie breaking. The result averages over the warm sample.

Check these expressions by an exact state count using sequential
insertion ranks. Compare it to full enumeration for small instances.
Also compare to simulation in unchanged jobs of three equally scaled
stages. Let durations be exp(s Z), with stationary standard normal
AR(1) processes Z independent across stages, s in {0.1, 0.4} and
coefficient in {0, 0.3, 0.6, 0.9}. Use 20,000 trajectories of 40
observations per setting, NumPy PCG64 seed 340116 and unchanged
server thresholds. Use the sum as the fourth channel. Log every
signal probability and its binomial interval. These controls check
assumptions and are excluded from real workload counts.

## Replay and ablations

Retain all 1,400 routine and 1,152 Sakila trajectories and each
group from the alarm comparison. Use the unchanged ranking,
trial rows, proper-subset votes, functional checks, independent
assessment and charging from that study. Compare with the
original two-high detector, the Bayesian adaptation, and a
three-high threshold-only alternative. On Sakila show the
plan-based trigger separately. Use timing for the new detectors
and the same plan-based ranking on timely Sakila alarms. Include
the rank pattern with no magnitude requirement, A alone, B alone,
and a four-reading run above the *fixed* 16-request maximum.
For the last three retain the two-high requirement. A and B
individually need not meet the 5% criterion for arbitrary widths.
Include failures. Show the number of earlier first signals,
silence, delay, supported complete decisions and paired changes
from two highs. No method is chosen using the evaluation labels.

## New live comparison

After the earlier cost pilot, fix 120 new seeds 864001 through
864120 in order. Each seed gives a new SQLite store workload
using the existing local harness with the default 24 prior and
12 changed requests. Reuse the schema and data generator. In
each block run three full experiments, the existing two-high
alarm, three-high and the primary rank alarm. Use each permutation
20 times, shuffled with seed 716921. Keep the same seed, 80-call
budget and pruned confirmation. Require the returns stage for the
extra disposable check. Count a live success if both a complete
rule and that check pass. Separately count alarms before the
change, silence and differences by seed. These outcomes are
about the live demonstration only, without independent timing
assessment. The saved answers must agree on replay. No
replacement of earlier results, selection among observed alarms
or new delay claims.

## Observed results on existing records

The exact enumeration retains the ages of the five largest values in
descending order. Age one is the latest observation. Use zero once a
value is too old to belong to a qualifying suffix. Every insertion rank
among the first t observations has probability 1/t. Delete a branch
when the first three ranks have ages 1 through 3 in any order, or the
first five include 1 through 4. Counting all surviving children gives
369 surviving states at the last step. The single-channel crossing
probability of A or B, before applying the size gate, is 0.01146514.
The four-channel upper bound is 4.5861% (4.8898% from the shorter
overlap argument). This is a bound on one alarm experiment with
exchangeable times. It does not include any later intervention tests.

For the larger log scale, these are **alarms in unchanged simulations**,
each out of 20,000. The small scale yields at most 117 for any
size-gated method. The raw rank rule alone can be very sensitive
to a changing noise pattern.

|Lag-one coefficient|Two|Three|Four above fixed maximum|A|B|A or B, no size|A or B with size|
|---:|---:|---:|---:|---:|---:|---:|---:|
|0|1,977|222|36|82|44|848|105|
|0.3|4,620|1,221|406|713|454|3,774|918|
|0.6|8,319|4,208|2,872|3,426|2,819|9,892|4,177|
|0.9|11,952|10,000|9,979|9,766|9,609|15,831|10,501|

The last two rows violate exchangeability. The last column reaches
20.9% and 52.5% despite the size check. On unchanged releases in
Repeat and One call, the new method signals 6/56 times on each.
Sakila sham and hot sham give 6/64 and 7/64. These measurements
also caution against assuming exchangeability on real executions.
None of those alarms produces a supported complete repair.

The next table reports **supported complete answers**, with the same
denominators as in [the broader comparison](alarms-to-rules.md).
A, B and the fixed-maximum alternative use the size check. Sakila
has seven timing channels including total, so the design uses B only.

|Alarm|Discovery /336|Repeat /336|One call /336|Sakila /960|
|---|---:|---:|---:|---:|
|Two highs|156|179|152|31|
|Three highs|159|183|158|33|
|Four above fixed maximum|164|184|150|35|
|A|159|176|145|34|
|B|165|181|159|35|
|Rank, no size|160|171|146|32|
|Rank with size|163|180|158|35|
|Bayesian comparison|166|180|151|25|
|Plan loss with two highs|–|–|–|37|

Against two highs, the new alarm gains and loses 11 and 4 answers in
Discovery, 8 and 7 in Repeat, 9 and 3 in One call, and 4 and 0 in Sakila.
For the three routine groups, every gain recovers an early stop and
every loss comes from silence. Median lag among timely alarms rises
from one to two requests (Sakila, three). Fewer early stops create
more work. In Discovery the same confirmation scheme now needs 19,518
calls over 336 releases, up from 18,214. The simple fixed maximum
and three highs are competitive. Retain two highs by default and
make the other choices explicit.

The null counts, Wilson intervals, first decisions, paired comparisons,
all other groups and costs are in [results/rank](../results/rank).
To recompute from the recorded panels, run

~~~sh
python scripts/rank_noise.py --out results/rank --verify
python scripts/rank_study.py --out results/rank --verify
python -m pytest tests/test_rank_alarm.py tests/test_experiment.py tests/test_portable_lab.py
~~~


## Three live alarms on the same seeds

We ran three new private stores per seed under balanced order
(commit 9c82cab, Python 3.12.14, SQLite 3.53.1, one logical CPU
of a shared server). This is a real execution of a deliberately
large index change. There is no independent timing assessment
in this separate demonstration.

|First alarm|Early|Silent|Timely|Median changed requests to alarm|Complete and validated|Decision executions|
|---|---:|---:|---:|---:|---:|---:|
|Two highs|24|0|96|2|96|6,912|
|Three highs|8|0|112|3|110|8,002|
|Rank, with size|3|1|116|3|116|8,352|

For rank versus two highs, 23 seeds succeeded only under rank,
three only under two, 93 in both and one in neither. Against
three highs the corresponding counts are 10, 4, 106 and 0.
Most additional calls pay for acting on more opportunities.
By physical position, the successes out of 40 are 35/32/29 for
two highs, 34/39/37 for three and 40/39/37 for rank.
[Complete archive](../results/rank-live) includes the order,
input tokens, times, outputs from the checks and the decisions.

~~~sh
python scripts/rank_live.py --out results/rank-live --verify
taskset -c 2 python scripts/rank_live.py --out runs/my-first-alarm
~~~

### Additional order check

After observing the counts, test all three pairs for the binary
endpoint above. Report two-sided conditional randomization values
and a Holm adjustment for the three tests. Within each comparison
hold the third method's assigned position fixed for every seed.
The two remaining methods were assigned to their positions in
balanced groups of 20 and 20 for each fixed position of the third.
Under a sharp null preserving every position outcome when swapping
these assigned methods, enumerate the difference in successes by
sampling 20 of 40 positions without replacement in each stratum.
Include ties in the tail comparison. The null rules out timing
spillovers that alter another position's outcome. Independent
fair swaps would be the wrong reference here. This is a check
on one randomized, controlled workload after a pilot. It is
not inference on a population of deployments.


|Comparison|Extra successes out of 120|Raw p|Holm p|
|---|---:|---:|---:|
|Three versus two|14|0.008462|0.016923|
|Rank versus two|20|0.000060|0.000180|
|Rank versus three|6|0.182994|0.182994|

The live comparison separates both alternatives from two highs
under this sharp null. It does not clearly distinguish rank from
three highs. Restrict this statement to the single SQLite exercise.
The replay comparisons and the simulated null checks have different
endpoints. See [the exact weights and counts](../results/rank-live/order.json).
The stored counts are in the order negative, zero, positive for the
difference of outcomes of the earlier and later positions.

~~~sh
python scripts/rank_order.py --out results/rank-live --verify
python -m pytest tests/test_rank_order.py
~~~

