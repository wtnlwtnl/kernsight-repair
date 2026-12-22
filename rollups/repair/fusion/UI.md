# Exercise the new compiler with the upstream harness

22 December 2026 UTC. We fixed this extension after seeing the five
probe costs on Fuse, the existing validation of Joint and the small
parser and diagnostic comparisons in the new experiment. We had not
run the compiletest suite on Fuse. Passing an object-file check does
little to test a change in how symbols are prepared for linking.

Use the **measured, uninstrumented** Fuse installation. Repeat exactly
the second condition of the [UI study](../ui/README.md) with the
standard library sources linked. Require the same compiler package
as for the workload measurements and the same upstream harness,
helper, commands, library files and input revisions as in the existing
Joint comparison. Include the full compile-only panel and both sets of
negative execution controls. Also repeat the [positive execution
checks](../ui/RUNTIME.md). Use the same process options and file
filters. Keep failures and ignored tests in every denominator.

Pair each result with Joint by file and revision. Compare the status
of each test, and compare reported failure text by digest where both
failed. Report any extra failures. Overlap is deliberate and we do
not add counts from execution controls to the original coverage.
A test selected for automatic execution can still be skipped by the
harness. Equivalent test status does not imply identical generated code,
identical behavior on every target or a successful full Rust test run.

## Replay

Complete [the main compiletest setup](../ui/README.md) and the
[fusion builds](README.md). Keep the original source tree, library and
harness. Run from `rollups/` in an isolated build environment. As in the
original study, the harness can execute code from the pinned Rust tests.

```sh
export PYTHONPATH=src:case:abi:mechanism:factorial:replication:repair:repair/transfer:repair/ui
out=$(mktemp -d)
for action in '--positive-controls' '' '--panic-controls' '--edition-controls'
do
  python repair/ui/upstream.py "$lab" "$fusion_builds" "$fusion_packs" \
    "$driver" "$scratch" "$out/tests" --labels fuse --rust-src $action
done
python -S src/fusion_ui.py --cases "$out/tests" --builds "$fusion_builds" \
    --output "$out/results"
```

Use the same lab and scratch paths across comparisons for the strongest
text comparison, since paths can enter a diagnostic. The comparison
above requires the original harness and helper. For reconstruction
using a different harness, collect the Joint inputs again as well.
With the archived files, `python -S src/fusion_ui.py` only reads the
records and does not run the compiler or tests.

## Results

With linked sources, Fuse and Joint returned the same status for all
2,148 revisions on 2,104 files. Both passed 2,115, failed 22 and
ignored 11. Each of the 22 shared failures had the same recorded
output hash. An unchanged failure is still a failure.
Under `--run auto`, both passed all 205 registered positive revisions
and both sets of negative controls (21 and four revisions). These
tests overlap the first comparison. The per-case rows and counts
come from the [saved events](ui/).

[Cases](results/fusion_ui.csv) · [Summary](results/fusion_ui_summary.csv)
