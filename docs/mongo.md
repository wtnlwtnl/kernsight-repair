# Can a short window independently support a triaged alert?

## Data and meaning

Use David Daly, *MongoDB Performance Test Result Dataset* (2021),
[Zenodo 5138516](https://doi.org/10.5281/zenodo.5138516), CC BY 4.0.
We use only the newer expanded_metrics tables. The legacy measurements
partly overlap. The original README warns that some series combine
different projects. The observations already aggregate test runs.
In [Daly 2020](https://arxiv.org/abs/2003.00584), change points flag
a range of revisions because performance tests skip commits. The
[2021 experience report](https://arxiv.org/abs/2101.10231) describes
a triage board that groups measurements by revision. The decision
unit is therefore material.

The publisher's selected change points carry 7,054 true_positive,
8,742 false_positive, 440 under_investigation and 271,427 not_triaged
statuses. Only the first two have determinate labels here. Treat
these as historical triage, without assuming a verified fault or
independent root cause. Neither discovery recall over the entire
history nor precision on unselected commits can be identified.
The labels can draw on more evidence than these short windows.
A disagreement can reflect a smaller or less persistent change,
a new change nearby, noise or a different triage objective.

We have inspected these counts, data structure, available series
lengths and metric names, project and revision multiplicities and
the earlier results of the short software experiments. We have not
tested any of the following methods against triage outcomes.

## Frozen cohort

1. Join on project, variant, task, test, measurement and arguments.
   Require a unique series, increasing Evergreen order, no reversed
   commit or Evergreen creation dates and exclusion of the suspect
   key list. At the reported order match the exact source result ID
   and, where provided, commit. Do not fill or reorder observations.
2. Keep only ops_per_sec, OperationThroughput, AverageLatency,
   LatencyMax, Latency50thPercentile, Latency80thPercentile,
   Latency90thPercentile, Latency95thPercentile, Latency99thPercentile.
   Require positive finite values throughout the series. Use their
   recorded values without inferring that every ops_per_sec series
   necessarily measures throughput.
3. Keep 24 before the reported order and 12 beginning with that order.
   This leaves 8,079 windows. Compare the last 36 values with the
   last 412 (400 before, 12 since) on exactly the 1,609 windows
   with enough history. These are overlapping subgroups. Count
   repeated tests, alerts, projects, build IDs and code revisions.
   Keep a separate cluster for a missing commit keyed by project and
   order. Do not count these as independent experiments.
4. Release the code to project just these data and a reduced table
   with values, labels, test and group keys. No author fields, email,
   issue text or commit messages. Credit the source and identify
   the transformations.

## Primary descriptive comparison

Can an operator corroborate a triaged change by the twelfth
recorded result, allowing either direction? The candidate is
given. This is retrospective filtering. The 36 observations end
at the same arrival for every method. Index the candidate by the
first observation on its right. A batch detector gets no hint
of its location inside the input.

* Read the released [BIPeC](bipec.md) and [Otava](otava.md)
  implementations with the same pins and defaults. Analyze the
  original one-dimensional values divided by the median of the
  first 16. Accept any returned change within two recorded samples
  of the candidate. Also report exact matches, without forcing a
  direction or a minimum effect. On the long subset rerun these
  two detectors on the 412 observed values. Keep per-call exceptions
  as no corroboration and report their count. No retrospective
  threshold tuning. At 412 both the primary and final overlapping
  BIPeC chunks can operate.
* For comparison, apply the existing **job** two-high rule on the
  36 points in both directions. Use the raw values for increases
  and their reciprocals for decreases. For each orientation use the
  first 16 to set the median and the larger of 1.25 and one plus
  four scaled median absolute deviations of the ratios. A split
  is the **start** of a maximal run of two or more highs after
  warmup. Use the same ±2 tolerance and exact-match diagnostics.
  Also score the same rule with a 1.05 floor, four deviations
  unchanged. This is a two-sided adaptation for triage.
* Include transparent checks using the candidate location. Compare
  the medians of the closest 12 values on either side. Keep a change
  when the larger divided by the smaller strictly exceeds 1.05 or
  1.25. Also apply the two-sided Mann–Whitney test at 0.05 to those
  same two groups with average ranks, tie correction, continuity
  correction and the asymptotic normal reference. Use no call for
  identical values. This is a score threshold under dependence.
  It does not give a significance guarantee for data-selected alerts.

For each label separately compute the fraction corroborated,
first per revision then averaged equally over revisions with
that label. The primary score is half of the mean confirmed
fraction plus one minus the mean dismissed fraction, i.e. balanced
accuracy with equal revision weights within each class. Provide
the alert-weighted confusion counts, as well as an any-alert
revision summary. There, classify a revision positive if at least
one of its eligible alerts is labeled positive, and similarly
aggregate detector decisions. Include the number of revisions
with mixed labels. As a concentration check, drop the five most
frequently represented revisions, selected without looking at
any label, breaking ties by lexicographic identifier. Report
results by throughput/latency field and by main versus versioned
project. Never train on these data.

## Secondary deployment diagnostic

Restrict the 36-point windows to publisher-reported drops in
the two rate fields and rises in the latency fields, using the
sign of percent_change only as a retrospective stratifier.
Ignore zeros. For these windows charge the **first upward cost
alarm** after the warm 16, i.e. the first increase in latency
or decline in a rate. Use reciprocals of rate values before
normalizing. Use 1.25 and 1.05 floors as above, and the unmodified
batch detectors at every prefix as in the earlier replay. For the
latter, keep the first returned upward split at or after index
16. Measure eligibility by arrival, never the reported split.
Record premature, timely (within the final 12 observations) and
silent outcomes, and median delay among timely alarms. There is
no downstream intervention in this dataset. These counts are
conditional on historical alerts, their reviewed status and
direction. Earlier alarms can be legitimate changes. No claim
of correctness for their rejection is possible.

