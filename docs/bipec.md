# From BIPeC change points to the first decision

[Lyu et al., ICSME 2024](https://doi.org/10.1109/ICSME58944.2024.00084)
combine Bayesian screening with PELT for database performance.
We read the [public paper](https://arxiv.org/abs/2408.12414)
and inspected the released
[implementation](https://github.com/SAP/BIPeC-A-Combined-Change-Point-Analyzer/tree/1e7c98d2297fa79630c52fbb01334020eb6a8e5c).
This comparison follows all [earlier alarms](alarms-to-rules.md).
At the [protocol revision](https://github.com/wtnlwtnl/kernsight-repair/commit/70edf7a)
we knew those earlier results. We had checked BIPeC on a toy shift
at index 20 with lengths 25 through 417. The rolling results below
were obtained after recording the choices.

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

## Results

Across 273,591 calls there were zero exceptions. The first alarm
on any channel gave the following counts. Each supported decision
covers every subset of local limits at the specified values.
Gains and losses count paired changes in support against the
original timing rule. A missing alarm earns no support.

|Group|Trials|Timely|Median lag|Supported/issued|Job only, supported|Gains|Losses|
|---|---:|---:|---:|---:|---:|---:|---:|
|Discovery|336|198|10|113/117|33|16|59|
|Repeat|336|215|10|133/136|40|12|58|
|One call|336|196|10.5|111/112|43|10|51|
|Sakila|960|650|10|24/26|8|2|9|

None of these alarms arrived early. The original timing rule
spent 44, 33, 39 and 115 opportunities early, with median lag
one for timely alarms in all four groups. Many later alarms
cannot recover the opportunities lost to silence. Both 5% variants
retained their respective support counts in the table.
For the 56 no-change jobs in each new routine run and the
two 64-case Sakila shams, there were 0, 1, 1 and 3 timely alarms.
No complete rule on those cases was supported.
See the [full table](../results/bipec/study.json).

The published call to PELT uses the installed dependency's
default step of five. The split grid matters in short series.
We keep the published results intact and test this choice
separately in a [sensitivity study](bipec-grid.md).

## Reproduction

For the offline check only the project's research environment is needed.
It reads the merged split locations, maps them to alarm arrivals and
recomputes pilot, decisions, assessment and cost from their source rows.

~~~sh
python scripts/bipec_study.py --root results --out results/bipec --verify
~~~

For new runs on the same streams we used an isolated CPython 3.10.22
environment in addition to the project's Python 3.12. Use the supplied
wheel hashes. Review the pinned external code before running it in a
disposable environment. The default source path is `data/bipec/src`.
The fetch command gets the seven individual files and checks their
SHA-256 against [the manifest](../manifests/bipec.json).

~~~sh
python scripts/bipec_trial.py --fetch --verify-source
python3.10 -m venv runs/bipec-env
runs/bipec-env/bin/python -m pip install --no-deps --only-binary=:all: --require-hashes -r manifests/bipec.lock
export MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
python scripts/bipec_trial.py --check
python scripts/bipec_trial.py
python scripts/bipec_study.py
~~~

A source check alone does not reproduce the numerical outcomes.
Compare `runs/bipec/study.json` with the published counts separately
from machine-specific timing fields. Use `--resume` on the trial
only if repeating an interrupted run in place.
