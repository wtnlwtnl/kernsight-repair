# From BIPeC change points to the first decision

[Lyu et al., ICSME 2024](https://doi.org/10.1109/ICSME58944.2024.00084)
combine Bayesian screening with PELT for database performance.
We read the [public paper](https://arxiv.org/abs/2408.12414)
and inspected the released
[implementation](https://github.com/SAP/BIPeC-A-Combined-Change-Point-Analyzer/tree/1e7c98d2297fa79630c52fbb01334020eb6a8e5c).
This comparison follows all [earlier alarms](alarms-to-rules.md).
Those data and results are known. We have verified the original
implementation on a toy shift at index 20 with lengths 25 through
417, but have not applied it to any of these traces.

## Fixed short-stream replay

Use the same 2,552 streams as the [Otava](otava.md) comparison.
Feed the **unmodified** DetectRegression.main a single-column
CSV (in memory) for each prefix, with the authors' six pinned
dependencies. Use its documented defaults, penalty 10, log-odds
threshold −5, stride 80 and chunk length 400. The source explicitly
runs a final partial window for short series. Include the initial
16 observations. Call the full detector at every subsequent
arrival using only the available prefix. Preserve the final
merged list and the time spent invoking the code. Repeating this
offline detector and using it in a downstream alarm and repair
comparison are our choices.

Use the same positive duration ratios as Otava. An upward change
requires a reported split with at least 16 observations to its
left and a higher arithmetic mean ratio in the segment after
the split than in the one before, bounded by neighboring splits
or series ends. Use raw ratios before the authors' normalization
for the relative comparison. Use zero-based split positions,
i.e. the index of the first subsequent observation. The alarm
time is the **arrival** of the first qualifying prefix, never
backdated to a split. Combine all channels by taking their earliest
alarm. Also report job-only triggers and the same two versions with
a greater-than-5% increase. No parameter search. Keep constant
channels, nonresponses and errors identifiable. Do not silently
repair the detector on hard cases.

Use each prefix's projected rank on the historical routines. On
Sakila use the plan rank at each method's own trigger. Only the
separate aligned monitor uses plan data at detection. Apply the
same pilot, confirmation and reassessment as in the complete-rule
comparison. Report alarms, lags and supported complete answers at
nominal values separately in all four main cohorts. Include all
controls and a comparison with the prior timing detector. An alarm
during the baseline consumes the sole opportunity. Do not tune
using either split error or recovery. Store full outputs for
repeatable readback without executing third-party code.

This comparison tests a short-prefix application of BIPeC. It
does not evaluate SAP's database test pipeline, its operational
workload, its tuning procedure or its published success rate.
Longer monitoring needs its own experiment.
