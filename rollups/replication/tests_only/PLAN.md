# Do selected matches recur even when only the tests changed?

22 December 2026 UTC. Exploratory diagnostic after the initial 31-task
[repetition](../PLAN.md) and most unflagged comparator measurements.
The archival test-only comparisons, local counts on the original 31
tasks, thresholds, members and costs by key are known. In particular,
the additional match B for #165464 is itself a tests-only version.
Three of the selected rollup–key pairs also occur in the 31 tasks.
No measurements in this new pass have been made at the time of writing.

## Selection

Use each of the 12 tests-only members with a match to a flagged x86-64
key of its own rollup in the **complete** main panels. See the [tree
check](../../context/REFERENCES.md). Within member take the matching
key with smallest archived parent count, then smallest cell ID. Retain
all members irrespective of cost, including the selected optimized
`ctfe-stress-5` build. Do not replace unavailable measurements. Give
each tests-only member one observation and also report unique rollups.
There are 11 rollups. Both versions in #164322 have the same selected
key and will use the same fresh whole and parent measurements.

## Experiment

For each selected key measure the original CI parent (P), whole (W)
and each tests-only member (T) as a separate build on P. Repeat every
version, including those in the earlier exercise, using only the two
[version controls](../DETERMINISM.md). Use the same runner, commands,
workload archive, one logical CPU per invocation, three new instrumented
processes, Cargo and compiler identity checks as in the original 31
tasks. Run rollups by increasing PR number. Within rollup shuffle the
list (P, W, then tests-only members in ascending number) with Python
`Random("tests-only-" + str(event))`. Reuse one P and W per key.
Do not infer wall-clock performance from these measurements.

The primary local check asks whether **both** T and W exceed P by
at least 0.2% on their medians. Also report each comparison separately,
strict increases, at least 0.1%, at least 0.5%, and a conservative
comparison of the minimum to the maximum. Compare the same ratios
on the service archive. The reporting rule for the archive was the
original service flag. The fixed margins are an additional analysis.
Give separate results excluding `include-blob` to check concentration.

The trees outside `tests/` agreed. Metadata, build IDs, layout and
other inputs can still differ. This is a diagnostic on **selected
positive matches**, without a claim that the true effect is zero.
It cannot estimate a false positive rate. Neither it nor a cross-study
difference in proportions identifies the effect of modifying compiler
sources.
