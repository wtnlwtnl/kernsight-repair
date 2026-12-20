# Accelerating the existing five-stage path

## Purpose and checks fixed before modifying the scoring code

This is engineering work on the original project, separate from the
performance-regression experiments. The system is not treated as a new
independent paper benchmark. Baseline **be1a95e** already makes tensor
training optional for the first detector, selects records by node before
scoring an event, and accepts the single-file metrics archive on the
third stage. Use its existing AMTrace-v2 Complex output from all five
steps as a reference. Do not change weak labels, fitting data, grid,
model, thresholds, forecast horizon or logging policy.

Target three sources of overhead visible in the code.

1. PyRCA input preparation repeatedly converts and cleans the same
   numeric time series. The raw deviation, directional deviation and
   first excursion use the same location and scale. Reuse them per
   event. Keep the separate routines available for differential tests.
   Preserve sorting with missing values and duplicate timestamps.
2. Weight selection evaluates all 1,001 validation weight vectors at
   step 0.1. Candidate scores are linear in the normalized weights.
   Accumulate terms in the original order. During **validation only**,
   count candidates ahead of the labeled one with the exact tie rule,
   then apply the same rank truncation and objective. Never use test
   labels to select any parameter. Preserve the general path for
   unsupported inputs. Compare every reported grid row, not only the
   winning composition.
3. For both the second and third stages, avoid redundant conversion
   and filling of ordinary finite numeric frames. Avoid repeated
   searches through a sorted time column when selecting windows.
   Retain the old path for data where assumptions do not hold.
   Preserve inclusive and exclusive endpoints and the insufficient
   history fallback. Do not replace HT or change the lagged model.

Check small adversarial examples first. Compare all newly emitted
CSV records with the archived run, preserving row order and
numerical outputs. Check reranking inputs on both validation and
test. Compare stable summary fields separately from run time,
absolute paths and environment metadata. If optimized output differs,
diagnose it before accepting a speed improvement.

Record the versioned command, input identity, number of rows and
the CPU and wall time for the full second and third modules.
For speed comparisons alternate the affected kernels on matched
records, in independently randomized order per block. Include direct
reference checks. Existing stage times are useful context only. They
come from an earlier run under different system loads. No theorem about
fresh workload performance or improvement in localization accuracy is
claimed.
### Paired timing design

Before collecting paired timings, fix the following sample and analysis.
Use a Linux process with one CPU in its affinity mask and one numerical
thread. For each of three kernels take 16 disjoint groups of 192 uniformly
shuffled row indices, without replacement, in a reproducible permutation.
Use the validation split for the PyRCA event and weight search, and the
test split for the lagged event. Reuse the exact CLI arguments and model.
Prepare both implementations' input arrays, node indexes and parsed rows
before timing. Keep the cached score matrices and the new batch preparation
**inside** the timed grid search. Warm up with one extra record per
implementation, then run both orders by independent fair coins for each
kernel and group, using seed 36299478 and separate random streams.
Include all events in each group even if their status is skipped. Disable
no model checks. Record process CPU and elapsed seconds separately.
Require identical serialized outputs within each pair. Report the median
reference/current ratio across paired groups and both orders separately.
The current CPU-time ratio is descriptive, with the 4th–13th sorted
ratios as an indication of spread across the 16 groups. The measurements
are repeated executions on one shared host. They do not estimate gains
for a different hardware or workflow population.
