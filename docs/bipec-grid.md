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
