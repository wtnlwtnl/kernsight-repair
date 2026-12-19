# A second opportunity for long incidents

The fixed primary evaluation found a duration trade-off. The multiple-scale
detector with its onset ranker identified 1,621 of 3,877 one-bin events, but
only 495 of 889 events lasting at least 16 bins. Corresponding retrospective
credits were 746 and 608 in the shipped pipeline. With the new ranker the old
alarms still gave 608 correct on long events. We have seen these subgroup
results. The following question and model are exploratory, even when learned
only from the training and validation partitions.

Can a detector issue an additional alert on evidence of an ongoing event
without access to its eventual duration, while preserving short-event recall?
Retain the frozen fast model, alert rule and ranking outputs. Fit an additional
binary detector on all training bins with the label *currently in an event*.
Fit a second root classifier on the same active bins. Keep the same features,
hyperparameters and seed as the onset learners. This deliberately gives
persistent incidents more training weight. Do not use duration at inference.

An independent slow alarm fires once upon accumulating w consecutive high
readings. Suppress it if a fast alarm already occurred during the same run.
Also test a minimum gap g from any earlier fast alert. A slow alert has no
effect on the state or emission of the fast detector. At equal timestamps give
priority to the fast alert and its onset ranker. A slow alert on its own uses
the active-bin ranker. A slow alert may displace an otherwise correct later
diagnosis. It cannot displace a first-bin diagnosis. Count every added alert.

Use validation-score quantiles from 0.65 to 0.999 (65 equally spaced levels),
w in {2, 3, 6} and g in {0, 2, 6, 15} minutes. Restart a run on a host/time
gap. Evaluate budgets allowing 5%, 10%, or 20% more alerts on validation.
The 10% tolerance is primary. Include the disabled option in each search.
Maximize validation top-one yield subject to strict validation F1 no lower
than the fast model and the relevant budget. Break ties by F1, fewer added
alarms, higher threshold, longer window and longer gap. Report actual test
cost even if the budget is exceeded. Avoid optimizing on test duration.
For attribution, compare with standalone state detection with its own
validation strict F1 calibration, a fixed fast ranker at extra alerts, and a
fast detector retuned for validation yield with the same 10% validation budget
and F1 floor. Report paired host uncertainty and per-duration differences,
including gains and losses due to replacement. No test threshold may consult
event boundaries. Additional success on these known hosts needs external
replication.

## Results on the held-out hosts

| Rule | Alerts | Strict F1 | Correct first diagnoses | One minute | At least 16 min |
|---|---:|---:|---:|---:|---:|
| Frozen onset or validation retune | 9,180 | .6101 | 4,633 | 1,621 | 495 |
| Active alone | 8,549 | .6214 | 4,547 | 1,264 | 650 |
| +5% on validation | 9,642 | .6127 | 4,794 | 1,624 | 593 |
| +10% on validation | 10,226 | .6102 | 4,907 | 1,626 | 615 |
| Same added alerts, onset ranker | 10,226 | .6102 | 4,918 | 1,630 | 601 |
| +20% on validation | 11,224 | .6026 | 5,075 | 1,638 | 636 |

There are 9,716 events on 154 held-out hosts. The primary rule uses three
consecutive active scores of at least 0.80868 and a six-minute gap. The
score is stored at full precision. There are 283 gains and nine losses,
a net improvement of 2.82 percentage points (paired host percentile
interval 2.37 to 3.33). On 889 long events the 120 additional correct
diagnoses include 125 gains and five losses. Extra alerts rose by
926/9,388 on validation and **1,046/9,180 or 11.4% on test**, exceeding
the nominal 10%. The active ranker does not improve the overall primary
count over sharing the onset ranker. The active-only F1 is highest here
but misses many brief cases. The selection objective matters.
[Recorded outcomes](../results/persistent.json).

## Additional test of a hard prefix budget

After observing this overshoot, test a strictly enforced alternative.
For each host and every prefix, at most floor(pF/100) secondary alerts
may have been issued, where F counts irrevocable primary alerts to date.
Use p in {5,10,20}, with 10 primary. Start each host with zero allowance.
Unused credits accumulate until deployment ends. No borrowing between
hosts or across future observations. At each otherwise eligible secondary
notification consume one credit if available. Drop the request otherwise.
No deferred emission. A primary alert never spends a credit.
A host with no primary alerts cannot receive a secondary alert under this
rule. The bound limits marginal volume, not the number of false positives.

Use the same fixed fast, active, and ranking models fitted above. For the
first control apply the 10% prefix constraint to the unchanged +10%
schedule and its active ranker. Separately allow validation search over
the same candidate schedules under each hard cap, keeping the F1 floor,
using either onset or active ranking for the extra alarms. Prefer the onset
ranker on equal objective, F1 and cost. Include no extra alarm as an option.
No changes to primary alarm timing. Archive the count of primary alerts
available at each added alert and reconstruct every prefix guarantee.
Report actual volume, gains and losses, long and short events, and host
intervals. Results remain exploratory because the test trade-off motivated
the rule. Compare against the unconstrained schedule without choosing a new
primary operating point based on this test.

## Host-prefix results

| Rule | Alarms | F1 | Correct at 1 | 1 minute | 16+ minutes |
|---|---:|---:|---:|---:|---:|
| Onset | 9,180 | .6101 | 4,633 | 1,621 | 495 |
| Clip existing +10% schedule | 9,564 | .6163 | 4,787 | 1,625 | 558 |
| Search under 5% cap | 9,512 | .6118 | 4,733 | 1,625 | 521 |
| Search under 10% cap | 9,892 | .6129 | 4,832 | 1,636 | 531 |
| Search under 20% cap | 10,487 | .6149 | 5,002 | 1,639 | 571 |

The selected 10% rule spent 712 of 851 credits earned across hosts.
It improved 206 event decisions, lost seven and reached 49.73% first-alert
yield, up 2.05 percentage points (95% host bootstrap interval 1.73 to 2.38).
For events of at least 16 minutes, the net gain was 36, compared to 63 with
simple clipping. The cap constrains volume on prefixes including those with
no events. Its cost includes lost opportunities when a host has earned no
credits. Each alarm on the [ledger](../results/units/budget-alarms.csv.gz)
preserves the original issue order within its policy. The [summary](../results/budget.json)
includes validation choices and all duration groups.
