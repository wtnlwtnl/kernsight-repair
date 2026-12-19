# Unlabelled transfer to KubeWatch

After seeing the AMTrace, RCAEval, Nezha and DéjàVu results, we selected a
new dataset while reviewing the 2026 ICSME programme. We have inspected its
schemata, training examples, timestamps and aggregate label coverage. No
predictions have been made for this dataset when fixing this document.
This is a separate external detection experiment with no training faults.

**Source.** Zhang et al., [ICSME 2026 Tool Demonstration and Data Showcase](https://doi.org/10.1109/ICSME67971.2026.00088),
[Zenodo 20095271](https://doi.org/10.5281/zenodo.20095271), Apache-2.0 per
record. Use the three processed ZIPs only, about 214 MiB. The raw archive is
14.5 GB compressed. Its data generation, normalization and labelling have not
been independently validated here. Raw inputs and third-party code stay out
of this repository.

The release describes nine days of normal operation and two with injections.
However the actual benchmark contains 44,232 training samples followed by
44,233 test samples per series. The datasets share the same timestamp ranges.
Training spans approximately 5.12 days. The first control-plane anomaly label
appears 936 samples into the test split. Never train through day nine.
Use first-column timestamps to identify 33 pod, 6 node and 1 control-plane
series by clock restart. Each test series has two one-hour interruptions.
The arrays do not expose entity names. Never carry state across a split,
between series or across gaps. Never assume a test entity has the same index
in training. A row is spaced ten seconds from the previous row within a
contiguous stretch. Overlapping five-minute KPI windows may strongly correlate.

**Labels.** Each test KPI has a corresponding binary flag. These flags use
alert context and injection provenance. There is no discrete, independently
verified root-cause column. Treat each maximal contiguous positive run of
*any* KPI of the same entity as one event. Match the first alarm inside that
run. Count all events, including those during warmup. At the alarm rank the
KPIs. Give fractional top-one credit for an active flag, averaging ties. As a
difficulty check report the expected credit of a uniform random KPI on exactly
the same hits. Do not call this scoring physical root-cause localization. The
controller never receives test-label indices, only emitted measurements.

**Methods.** Start from three horizons 1, 3, 6. Forward-fill within each
contiguous segment and use zero before first observation. Mask a currently
missing KPI before comparing candidates. Require 36 preceding warm readings.
Use standard deviation plus a 0.1 floor in these preprocessed units. Compare

- A fixed-reference level score using mean and deviation of the 36 warm rows,
  and Page's two-sided CUSUM from these levels with drift 0.5.
- The absolute latest shift against the immediately preceding 36 samples,
  the maximum absolute shift over three disjoint-reference horizons, and the
  absolute same-sign minimum of these three shifts.
- A sustained score using the mean of the last six samples against up to 360
  preceding rows. Require three successive contrasts with the same direction,
  using the minimum magnitude. Extend this with the latest shift above via
  a maximum of normalized latest and sustained scores. These two views
  correspond to sudden and sustained evidence. They do not require access to
  supervised event labels in this new collection.

**Calibration.** In the first half of each training timeline estimate a scale
for each view at each level, pooling finite maxima over complete nonoverlapping
30-minute windows across entities. Use their median with a floor of 1e-8.
In the second half of each training series, starting fresh, calibrate each
method at a nominal 10% probability of any exceedance per 30 minutes with
the upper order statistic used for RCAEval. The threshold for the maximum
is calibrated once on its combined score. Run 5% and 20% as sensitivity
checks. All thresholds are per level, pooled over training entities. Use
strict exceedance. Issue an alert upon entry into a high run with 30 samples
of refractory time measured from the last issued alert. On a gap restart
the refractory period, reference and warmup. Report unique matches, strict
precision, recall, F1, delay, flag agreement and unmatched alarms per
observed entity-day. Baselines keep the same suppression and calibration
rules. Treat differences descriptively because of overlapping windows, few
time periods and shared events. No ranking against a published KubeWatch
leaderboard is intended.

### Added controls before running KubeWatch

After reading the definitions in [When Foundation Models are One-Liners,
ICLR 2026](https://proceedings.iclr.cc/paper_files/paper/2026/hash/cf70320e93c08b39b1b29a348097a376-Abstract-Conference.html),
include two additional controls on the supplied preprocessed channels.
Use the population variance of the last 36 readings including the current one,
and squared error of the current reading against the preceding 36 (Last-36).
Assign both scores to the time the last input becomes available. The paper
places variance at the centre, which would expose future evidence in this
experiment. Do not use the centred residual. These controls use the same
warmup, missing-value handling, calibration and suppression as the seven
original rules. The main comparison and its thresholds are unchanged.

## Observed results

At nominal alpha .10 there are 142 control-plane, 401 node and 1,179 pod
events. The control-plane data have one entity. The combined rule has the
largest F1 there (.660, 103 matches on 170 alerts) and its top metric is
flagged on 69.7% of all events, compared with 5.1% for uniform choice at
the same times. It produces 13.09 unmatched alarms per observed entity-day.
Moving variance reaches .492 F1 on nodes with a 90-second median delay,
compared with .446 and 20 seconds for the combined rule. Last-36 reaches
the largest all-event top-metric flag agreement on nodes (42.6%), with
8.17 unmatched alerts per entity-day. At pod level a level threshold
reaches .371 F1, while the latest standardized change has the largest
metric agreement (37.5%). The combined rule obtains .362 F1 and 34.1%
agreement. Compare all three budgets, delays and alarm costs in the
[complete results](../results/kubewatch.json). A common nominal calibration
budget did not equalize actual false-alarm costs across methods or levels.
This does not identify a uniformly preferred detector.
