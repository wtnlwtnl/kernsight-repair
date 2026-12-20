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

## Results

On the full AMTrace-v2 Complex run, **8 CSV files match byte for
byte** across 99,976 output rows, including the 1,001 tested weights.
These counts include repeated events in different stages. Stable
fields of all 9 JSON documents also match. File locations are
canonicalized. The omitted fields are environment, creation date
and runtime in seconds. We initially stopped on a discrepancy in
third-stage input metadata. The reference listed nine parts of the
metrics archive, the rerun one joined file. The revised check reads
both streams in recorded order and requires the same byte count
and SHA-256 before accepting either layout. We ran the stages again
from scratch with that check. See the
[full inventory](../results/legacy-speed/comparison.json).

|Phase|CSV rows in this phase|CPU s|Elapsed s|
|---|---:|---:|---:|
|PyRCA validation|6,607|104.64|717.13|
|PyRCA test|6,677|112.27|495.19|
|Weight search and rank outputs|14,285|8.20|29.64|
|Lagged model and merged output|72,407|64.57|233.97|

This run shared a CPU with other work at a reduced process
priority. Its elapsed times are included for traceability.
The ratios below come only from the randomized paired runs.

|Kernel|CPU ratio|4th–13th|Faster|Reference first|Current first|Elapsed ratio|
|---|---:|---:|---:|---:|---:|---:|
|PyRCA event scoring|3.90|3.68–4.36|16/16|3.84 (3)|3.91 (13)|4.05|
|Validation grid|41.33|34.73–47.79|16/16|41.00 (5)|41.66 (11)|41.29|
|Lagged event scoring|2.05|1.89–2.20|16/16|2.08 (6)|2.01 (10)|2.05|

Numbers in parentheses give block counts. They reflect the
randomized order, including the unbalanced first comparison.
[Paired observations and digests](../results/legacy-speed/) cover
the three targeted computations. The grid result does not include
reading the input files and writing the final event tables.
These ratios do not apply to end-to-end training, detection or
repair. The optimization did not change the measured accuracy.

## Verification and reproduction

On a checkout of this revision, the two checks below verify the
source identity, consistency of the recorded digests and the
arithmetic on the archived timing blocks. They do not read the
original input or output files. Use Python 3.12.

~~~sh
python scripts/legacy_speed.py --out results/legacy-speed --verify
python scripts/legacy_pairs.py --out results/legacy-speed --verify
~~~

To measure again use a **fresh** detached worktree for the reference.
Use the research environment plus the extra dependencies in the
[legacy instructions](reproduce.md). Keep input, reference outputs
and the updated code in that same worktree by switching only the
tracked revision once the reference has finished. Use a CPU number
in the allowed affinity mask in place of 0 as needed. Run on Linux.

~~~sh
revision=$(git rev-parse HEAD)
git worktree add --detach ../measure-legacy be1a95e6cd97f8a899c0afdb67c27b7f0a7a2724
cd ../measure-legacy
export MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
python scripts/fetch_data.py amtrace
python scripts/prepare_legacy.py
taskset -c 0 python run_kernsight_rca.py --dataset amtrace-v2-complex --stage all
git switch --detach "$revision"
taskset -c 0 python scripts/legacy_speed.py
taskset -c 0 python scripts/legacy_pairs.py
~~~

Both commands place new comparisons under `runs/legacy-speed`.
A reference using one joined archive can already have identical
file paths. The byte-stream check is still applied. For edge cases
run `python -m pytest tests/test_legacy_scores.py` with PyRCA installed.
