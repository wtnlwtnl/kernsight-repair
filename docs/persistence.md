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
