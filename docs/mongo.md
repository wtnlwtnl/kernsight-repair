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
the earlier results of the short software experiments. At the [protocol
revision](https://github.com/wtnlwtnl/kernsight-repair/commit/0790fc3)
we had not tested these methods against triage outcomes.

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

## Findings

Eight thousand and seventy-nine alerts represent 737 tests, 3,543
series and 929 revisions. Of these revisions, 113 have at least one
confirmed alert, 882 have at least one dismissal and 66 have both.
Five revisions account for 1,865 windows. We give the fractions of
confirmed and dismissed alerts corroborated after averaging equally
over revisions in each class. TP and FP below count individual alerts
out of 3,132 and 4,947 respectively. Drop 5 repeats the balanced
score on the remaining 924 revisions.

|Check|Confirmed|Dismissed|Balanced|Drop 5|TP|FP|
|---|---:|---:|---:|---:|---:|---:|
|BIPeC|.337|.031|.653|.645|1,916|224|
|Otava|.831|.520|.656|.653|2,957|3,322|
|Two highs at 25%|.385|.091|.647|.643|1,436|462|
|Two highs at 5%|.716|.194|.761|.758|2,431|1,307|
|Median at 25%, location given|.455|.123|.666|.664|1,618|611|
|Median at 5%, location given|.952|.597|.677|.677|3,085|4,037|
|Rank sum, location given|.893|.825|.534|.532|3,029|4,282|

The two batch methods give close balanced scores for very different
reasons. BIPeC corroborates fewer from both classes. On the 1,609
paired windows from 93 revisions, increasing history from 36 to 412
points changes the respective BIPeC and Otava scores from .669 to
.610 and from .578 to .593. Neither result is representative of
unreviewed commits. No detector call raised an exception.

A split exactly at 24 is outside BIPeC's five-point grid for
36 observations. All 2,140 matches within two observations are at
25. For 412 observations the first 400-point chunk ends just
before the candidate. The final chunk starts at 12. All 447
matches are at 402 rather than 400. Consequently exact-match
scores of .500 are not a fair measure of its detection ability.
See the [separate grid check](bipec-grid.md).

For the 3,977 alerts with the cost-increase direction, 1,629 were
confirmed and 2,348 dismissed. Count the first arrival only. In
this table TP and FP use a timely alarm as the decision. Lag is
measured in recorded results, conditional on a timely alarm.

|First alarm|Early|Timely|Silent|Median lag|TP|FP|Balanced|
|---|---:|---:|---:|---:|---:|---:|---:|
|BIPeC|0|1,035|2,942|10|873|162|.631|
|Otava|715|2,961|301|0|1,161|1,800|.523|
|Two highs at 25%|95|1,260|2,622|1|923|337|.676|
|Two highs at 5%|269|2,065|1,643|1|1,261|804|.747|

The 5% rule is an informative **sensitivity control**. It was not
used to nominate repairs on this data or to replace the main rule.
See the [raw tallies and all strata](../results/mongo/study.json)
and the [data credit](../results/mongo/NOTICE.md).

## Reproduction

No database engine is needed. The offline audit checks the archived
split positions, alarms, filter outcomes, sensitivity analyses and
counts. To re-create the window selection, download the original
compressed tar archive linked above. With pymongo 4.20.3 available
for BSON decoding, give its local path in the second command.
The full archive checksum and the projection are both checked.
No changes or writes to the original database are involved.

~~~sh
python scripts/mongo_study.py --root results/mongo --out results/mongo --verify
python scripts/mongo_data.py --archive /path/to/archive.tgz --out results/mongo --verify
~~~

For a new detector run, first prepare the source and environments
in [BIPeC](bipec.md) and [Otava](otava.md). These commands use the
published window projection. They do not fetch the MongoDB archive.

~~~sh
export MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
python scripts/mongo_trial.py --source data/bipec/src --bipec runs/bipec-env/bin/python --otava .venv-detector/bin/python --check
python scripts/mongo_trial.py --source data/bipec/src --bipec runs/bipec-env/bin/python --otava .venv-detector/bin/python
python scripts/mongo_study.py
~~~

Use a fresh output directory or add `--resume` to an interrupted
trial. Elapsed times may differ across machines.
