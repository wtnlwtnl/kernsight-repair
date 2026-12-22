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

## Installation order as a control

22 December UTC, after the first series and during the second,
before inspecting any durations from that second series. In the first
series an identical copy of W had a lower median elapsed time on all
seven tasks, by up to 8.45%. On four tasks the sign held in all four
groups. Balanced invocation order does not vary the installation order.
There could be effects of the particular installed copies. We will
make an exploratory check on this same host without changing either
campaign above.

* Use the second set of four roles, with Fuse, W, Joint and a second
  copy of W, for 24 separate sets of freshly unpacked installations.
  Preserve paths, input bytes, file hashes, command arguments, host
  load restriction and CPU. Use every order of unpacking the four
  roles exactly once. The LLVM library remains shared throughout.
  Reinstallation changes neither compiler source nor compiler bytes.
* Use two warm-up blocks and four measured blocks per installation.
  Again use all 24 orders of invocation exactly four times per input
  in the measured blocks. Within each installation a given role occupies
  each position once per input. Use the fixed string `165760-native-03`
  for the schedule. On interruption retain complete sets, reinstall the
  first incomplete set and record the restart. Do not discard failures.
* For each of the seven inputs compare Fuse against Joint, Fuse and
  Joint against W, and the two W roles. Use elapsed and child CPU time
  separately. Show all four contrasts without ranking by observed size.
  Compute the median of the paired percentage changes in each
  installation. Give the median, quartiles, full range and sign counts
  of those 24 medians. Report failures, completeness and same-copy
  contrasts on the identical scale. As a diagnostic, split the same-copy
  changes by whether the copy was unpacked before or after W. The
  primary quantities are the unsplit distributions.
* This is a check for repeatability across sets of installed files on
  one guest. It is not a test of a specific cause of timing variation.
  We have not changed the time range for any earlier result. Retain
  the original estimates even if the sign changes. No stopping on a
  measured difference, pooling distinct tasks, tests of significance
  or declarations of practical equivalence.

The [reinstall driver](reinstall.py) uses the same command preparation
and timing functions. The [scorer](../../src/install_results.py) verifies
all order and package identities and writes one row per task, contrast,
metric and installation to `installs.csv`. Only installations with four
valid pairs contribute to the corresponding distribution in
`summary.csv`. `counts.csv` reports failures including warm-ups.

```sh
taskset -c 1 python -u repair/native/reinstall.py "$inputs" "$llvm" "$builds" \
  "$packs" "$original" "$work" "$out/installs/observations.json.gz" \
  "$fbuilds" "$fpacks"
python -S src/install_results.py --observed "$out/installs/observations.json.gz" \
  --builds "$builds" --original "$original" --fusion-builds "$fbuilds" \
  --output "$out/installs/results"
```

Keep the workspace free of other study workloads while timing. The
offline command on the released data is `python -S src/install_results.py`.

## Outcomes and limitations

All three series completed on CPU 1 without restarts or failed commands.
The count of **8,064 measured invocations** excludes 56, 56 and 1,344
warm-ups respectively. These are repeats of seven commands on the same
guest. There was no concurrent compiler experiment. Other activity in
the guest, host scheduling, virtualization and file placement were not
under experimental control.

* [First paired results](results/paired.csv). Joint had a lower median
  elapsed time than W on all seven tasks. Only Docs and Path 1 had
  that sign in all four groups of 24. But X, a copy with identical
  files to W, had a lower median elapsed time than W on all seven as
  well and on four in all groups. For Path 1 its paired median change
  was −8.45% in elapsed and −10.32% in child CPU time.
* [Second paired results](followup/results/paired.csv). For Fuse against
  Joint the group medians of elapsed changes spanned zero on every input.
  The medians over all 96 blocks were +1.70% and +0.63% for Debug and
  Optimized. The anticipated direction for these two link commands did
  not hold. X again had lower median elapsed times than W on all tasks.
  X and W were unpacked fourth and second, respectively, in both series.
* We fixed two warm-ups in advance.
  In the [first](results/roles.csv) and [second](followup/results/roles.csv)
  sets of 28 task–role pairs, 11 first warm-up durations exceeded the
  corresponding median elapsed time in each set. On the second warm-up
  this was true of 13 and 7 durations respectively. Neither warm-up
  was used in the paired estimates.
* [Repeated installation](installs/results/summary.csv). For Debug
  the median change of X relative to W was +9.17% in the twelve
  installations that unpacked X before W and −5.27% in the other twelve.
  Six of the seven median contrasts changed sign between these groups.
  On Docs, both favored W. Installation order is associated with the
  observed changes. We have no evidence identifying which underlying
  process is responsible. Results for the two identical copies show why
  merely randomizing command order can leave important sources of bias.
* Fuse beat Joint on elapsed time in 10 of the 24 installations on Debug
  and 11 of 24 on Optimized. Across installations the paired medians
  changed by +0.75% and +0.95%, respectively, with each interquartile
  range spanning zero. We cannot establish a timing benefit or
  equivalence. Inspect [every installation](installs/results/installs.csv)
  before interpreting even a direction. An instruction saving in a
  particular compiler process remains a different outcome.
