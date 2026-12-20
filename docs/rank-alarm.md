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
