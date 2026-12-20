# Sensitivity to BIPeC resolution and penalty

This is a **post hoc** mechanism check after inspecting the
[short job streams](bipec.md) and [MongoDB](mongo.md)
default runs. We know the outcomes including the split offsets
of one and two on the two MongoDB history lengths. We have not
applied these variants to them. The grid is an inherited default
in ruptures, not an empirical claim by the BIPeC authors.

## Contrasts fixed before the follow-up

Keep the original curves and evaluate two **adaptations**:

* Set the PELT jump to one instead of five. Keep penalty ten.
* Keep jump one and halve the penalty to five.

The first tests whether the inability to propose four out of
five positions in a chunk is consequential. The second tests
whether the default penalty discourages short segments. Compare
the second against the first, without claiming an independent
effect at jump five. No threshold sweep. Do not replace the
original method or take the best result per application. Our
adapter swaps the PELT constructor in the upstream Python module
and sets its penalty. The same CSV reader, normalization,
Bayesian prefilter, chunking and merger still execute.

Run on all 2,552 short job trajectories, including controls. Use
every prefix, first visible upward split, any channel, recompute
rank and take the same downstream decisions as before. Retain
support at the nominal limits for a complete rule as the main
quantity. Show gains and losses versus the preceding variant,
first opportunity costs, early alarms and lags. Count failed
calls and time spent. No timing comparison across grid runs
under different machine loads.

On the 8,079 MongoDB windows use the **36** observed values
without the candidate mark. Report balanced corroboration at
tolerance two for continuity with the initial study and exact
splits to assess resolution. Retain the corresponding signed
rolling replay on all 3,977 cost increases. The 412-point
comparison remains a default-detector history check. The
per-sample grid increases the cost of PELT on long histories.
The MongoDB triage weights and signs are unchanged. Neither
the project nor the official method is trained on these outcomes.

## What changed

Rows use the alarm to choose *when* to rank and test exactly the
same repair policy. D, R and O are separate runs on the same 336
controlled changes. S is the 960 index cases. Counts include
unsuccessful trials. Lag is the median on timely alarms only.
Gained and lost count supported complete rules versus the row
immediately above in each group.

| Run | Jump | Penalty | Early | Silent | Lag | Supported / issued | Gained | Lost | Decision calls |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| D | 5 | 10 | 0 | 138 | 10 | 113 / 117 | | | 13,050 |
| D | 1 | 10 | 0 | 47 | 10 | 157 / 163 | 44 | 0 | 19,121 |
| D | 1 | 5 | 8 | 6 | 5 | 174 / 180 | 21 | 4 | 20,958 |
| R | 5 | 10 | 0 | 121 | 10 | 133 / 136 | | | 14,863 |
| R | 1 | 10 | 0 | 41 | 10 | 181 / 185 | 48 | 0 | 20,131 |
| R | 1 | 5 | 11 | 8 | 5 | 192 / 196 | 14 | 3 | 21,633 |
| O | 5 | 10 | 0 | 140 | 10.5 | 111 / 112 | | | 12,644 |
| O | 1 | 10 | 0 | 50 | 10 | 154 / 156 | 43 | 0 | 18,278 |
| O | 1 | 5 | 12 | 5 | 5 | 164 / 167 | 13 | 3 | 20,115 |
| S | 5 | 10 | 0 | 310 | 10 | 24 / 26 | | | 18,070 |
| S | 1 | 10 | 3 | 108 | 10 | 37 / 39 | 13 | 0 | 24,225 |
| S | 1 | 5 | 27 | 84 | 5 | 36 / 38 | 0 | 1 | 24,121 |

With the denser grid alone the count exceeds that of the two-high
alarm on each set (156, 179, 152, 31). The difference on D is one
rule. At penalty five we see more supported rules on D, R and O,
with more calls than two highs (18,214, 19,912, 18,538). On S the
last change reduces support by one. Across R and O the lower
penalty admits 19 alarms on unchanged streams including two
before the designated switch. None issues a rule. See all control
groups in [study.json](../results/bipec-grid/study.json). No
operating point is selected on these outcomes.

| Jump | Penalty | Confirmed within two / 3,132 | Dismissed within two / 4,947 | Balanced | Exact confirmed | Exact dismissed |
|---:|---:|---:|---:|---:|---:|---:|
| 5 | 10 | 1,916 | 224 | .653 | 0 | 0 |
| 1 | 10 | 2,085 | 451 | .676 | 2,046 | 387 |
| 1 | 5 | 2,789 | 2,430 | .712 | 2,675 | 2,051 |

Balanced averages labels and gives each revision equal weight
within a label. It cannot be read off the two pooled counts.
On signed prefix replay, the three settings give 0, 0, 71 early
and 1,035, 1,314, 2,706 timely first alarms among 3,977 increases.
Median delays at a timely signal were 10, 9 and 5 observations.
All of these comparisons are conditional on prior operator triage.
The lower penalty corroborates nearly half of dismissed alerts.

## Reproduction

Use the [BIPeC installation](bipec.md) and the original archived
inputs. The two new settings each made 361,210 calls with zero
failed calls. The child measured 3,646 and 3,586 seconds across
their loops, including prefix construction and parsing. These
are elapsed times under shared load, not single-query latencies.

~~~sh
export MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
python scripts/bipec_grid_trial.py --check
python scripts/bipec_grid_trial.py
python scripts/bipec_grid_study.py
python scripts/bipec_grid_study.py --root results --out results/bipec-grid --verify
~~~

Only the last command uses just the archived calls. It verifies
that the reference outcomes still match the original replays and
recomputes every paired change from those decisions and the two
sets of stored split positions.

