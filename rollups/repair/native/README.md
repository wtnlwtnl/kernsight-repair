# Native commands and a same-build control

[Protocol](PLAN.md) · [Driver](run.py) · [Offline calculations](../../src/native_results.py)

The question concerns command costs on this guest. The instruction
experiment follows the compiler process under Cachegrind. Here we start a
native command and wait for it to finish. For Hello this includes the
external linker. A decrease in one quantity need not yield a detectable
decrease in the other.

## Obtaining and rerunning the inputs

From `rollups/` use the three compiler packages for `parent`, `whole` and
`joint` in the [transfer run](../transfer/README.md). The data release
contains the build records and hashes. Rebuild the actual packages on
the measurement host. Before releasing the original #165760 source
scratch area, keep copies of `helloworld.rs`, `unused-warnings.rs` and
`derive.rs`. Keep the corresponding `llvm/lib` with the shared library and
its symbolic link. The transfer scratch `llvm` directory is also suitable.
The balanced run does not need a Rust source checkout. The driver derives
the seven invocations from the saved repair measurements on Whole, changing
object output to linking on both Hello tasks. Before starting the campaign,
we checked the commands, exit status and output paths on the separate Both
build, without collecting timings. In parse-only mode there is no output
file. A metadata check of a binary can create an empty .rmeta file.

Set `inputs`, `llvm`, `builds`, `packs` and `original` to the three-input
directory, shared-library directory, compiler records, packed installations
and original six-arm results. Use absolute paths for private scratch
directories outside the package. The work filesystem must support
execution. Reserve space for four unpacked compiler installations. Choose
an available CPU. Use the load description that applies to the session.

```sh
export PYTHONPATH=src:case:abi:mechanism:factorial:replication:repair:repair/transfer
taskset -c 1 python -u repair/native/run.py "$inputs" "$llvm" "$builds" \
  "$packs" "$original" "$work" "$out/observations.json.gz" \
  --load no-other-study-job
python -S src/native_results.py --observed "$out/observations.json.gz" \
  --builds "$builds" --original "$original" --output "$out/results"
```

Before a fresh run, remove no retained observations. Choose a new output
path. If a process was interrupted, the next invocation checks the
partial record, verifies the fixed CPU, repeats warm-up, and resumes
at the next complete block boundary. An abandoned `job` directory must
first be moved outside the scratch area. It is never silently overwritten.

The elapsed clock uses `perf_counter_ns` immediately around the native
invocation. The CPU figure sums the changes in user and system microseconds
reported for waited-for children of this sequential Python driver.
Preparing the working directory, copying the input, selecting the compiler
and checking its products are outside both clocks. Each unpacked installation
is moved to exactly the same absolute path before use and checked against
its original digests before and after the run. The primary study has
96 matched blocks after two warm-up blocks. The second measurement of Whole
uses a separate extraction of exactly the same package.

The offline verifier rebuilds every order and checks the source,
command, version and output records. The two derived metrics are
`elapsed` and `cpu`. In `paired.csv` and `groups.csv` a contrast `ab` is
100 times the within-block ratio of a to b minus 100. A negative sign
means a lower cost for a. We use p for parent, w and x for copies of
Whole, and j for Joint. An unsuccessful command keeps its row and
diagnostic digest. A pair depending on that command is missing. We never
classify a sign as stable on an incomplete series.

## Second campaign

The [additional experiment](FOLLOWUP.md) replaces p with f for Fuse.
The saved specification names a different ordering seed. We kept all 98
orders of the original campaign (including warm-ups) unchanged. The test in
[the native schedule checks](../../tests/test_native_results.py) compares these
to a fingerprint taken from the first implementation.

Use the commands and settings above. For the driver add
`--fusion "$fbuilds" "$fpacks"`, where the two directories contain the
[additional build](../fusion/README.md). Keep the first campaign's inputs,
LLVM library, original build and package paths and scratch path. Select
a different output directory for the second record. For the offline scorer
add `--followup --fusion-builds "$fbuilds"` and point `--observed` and
`--output` to the second campaign. For the archived results one can run

```sh
python -S src/native_results.py
python -S src/native_results.py --followup
```

The second campaign reports fj, fw, jw and xw. The sign convention is
the same as before, so fj below zero means Fuse required less time than
Joint. All ratios pair commands in the same block of a single campaign.
