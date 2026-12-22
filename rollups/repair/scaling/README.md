# Holding the program fixed while varying the dependency

[Plan](PLAN.md) · [Source versions](inputs.json) · [Downloads and hashes](resources.json) · [Dependency generator](../../src/scaling_inputs.py) · [Measurements](experiment.py) · [Analysis](../../src/scaling_results.py)

## What can this experiment establish?

The first [Debug Hello check](../fusion/results/fusion_matrix.csv)
showed 2,346 visits in each of two scans and just one reused name.
The Rust dynamic library example had 1,868 reused names, but involved
a different program and a different crate type. The two settings alone
cannot tell us what made one build cheaper.

Here a single program imports a Rust library, adds one to 41 and prints
the answer. We supply the compiler with one of nine precompiled
libraries. Only the dependency varies. All builds of the executable
compile the same source. Compare two sizes within one family or
compare named symbols with ordinary Rust names at a single size.
The extra functions have the same bodies and signatures. The family
with explicit names has one extra directive per function. This can
also change metadata, name length and how linkers treat the functions.
Check the counter values on each command. Requested exports and
symbols actually visited can differ.

The compiler version is tied to a late observation of Rust after
the older rollup where we noticed the issue. The original shared
scan and assertion patches applied unchanged to the [two files](inputs.json)
in that revision. We also checked the four files affected by this
edit and the [reexport edits](../reexports/README.md) against their
GitHub blobs on the same revision. The reexport patches initially
applied with line offsets. This later-revision comparison uses only
the scan patch.

## Reading the records

* The builds share the compiler and LLVM settings from the subset
  experiments. `base` is the later Rust revision. `shared` adds just
  the scan edit. `checked` also runs the old code and compares both
  symbol lists. Only the first two are profiled.
* Each task records the exact argument lists and compiler and library
  hashes. An untimed checker runs first. The two measured roles then
  alternate their order across three pairs. At a given size, ordinary
  and named inputs share a CPU. The two primary contrasts use the
  same CPU even at the two ends of the size series. CPU assignments
  and commands are in the observations.
* Positive values of S in the cell table mean fewer compiler
  instructions with the patch. For the interval, subtract the largest
  candidate count from the smallest baseline count and conversely.
  The middle estimate uses medians. These ranges are over repeats on
  fixed binaries. They have no specified statistical coverage.
* The contrast table reports S for one group minus S for its control.
  Each row has three versions, one per output mode and the difference
  of the two. The last takes the object difference away from the
  executable difference. It can remove variation that affects both
  modes identically. There is no assumption that it always will.
* Each failed application run, timeout or compiler rejection makes
  its cell unavailable for the contrast. A broken source pin, missing
  profiler output or inconsistent binary identity rejects the analysis.

## Rebuilding

Use the same Linux x86-64 tools described in the [build instructions](../../factorial/README.md).
The online build compiles the pinned Rust sources, fetches exact Cargo
dependencies and runs the generated test binaries. Use an isolated
workspace. Archive analysis alone runs none of them. Personal paths
and working directories can affect the binaries produced.

From `rollups/`, select available CPU numbers and a new work directory
outside the checkout. No source file under an existing checkout is
patched. Start with a short audit to fetch and verify the archives.
If using a populated archive directory, pass `--archives` on both calls.

```sh
export PYTHONPATH=src:case:abi:mechanism:factorial:replication:repair:repair/transfer:repair/scaling
out=$(mktemp -d)
python repair/scaling/experiment.py "$out/lab" "$out/data" --phase audit --cpus 0 1 2
python repair/scaling/experiment.py "$out/lab" "$out/data" --cpus 0 1 2
python -S src/scaling_results.py --measured "$out/data" --output "$out/tables"
```

With archived observations use `python -S src/scaling_results.py`.
The resulting tables have prefix `scaling_` and suffixes `builds`,
`calls`, `cells` and `contrasts`.

## Results on #167996

All 108 measured compilations and 18 untimed checks succeeded. The
checker found the same entries in the same order. All 63 invocations
with executable output also ran the program and obtained the expected
answer. As a further check after measurement, for every fixed setting
we counted distinct output hashes across the seven calls. Each of the
18 settings had one. The [individual files and counts](results/scaling_calls.csv)
and [per-setting results](results/scaling_cells.csv) separate these checks.

| Extra functions | Visits, both naming conventions | Names reused, ordinary / explicit | Saved with ordinary names | Saved with explicit names |
|---:|---:|---:|---:|---:|
| 0 | 2,370 | 1 (common) | 94,157 | 94,157 |
| 16 | 2,386 | 1 / 17 | 93,955 | 118,843 |
| 128 | 2,498 | 1 / 129 | 101,281 | 269,978 |
| 1,024 | 3,394 | 1 / 1,025 | 129,528 | 1,465,849 |
| 4,096 | 6,466 | 1 / 4,097 | 224,547 | 6,061,279 |

These are savings of compiler instructions for executable output,
relative to the unmodified **same** revision for each naming condition.
The last entry is 3.93% of 154,342,836. The zero-size reference is one
measurement used in both columns. These are controlled changes to the
number of exports in a dependency. The source text compiled in the
profiled command is the same throughout.

We computed the [planned contrasts](results/scaling_contrasts.csv) from medians and from all observed pairs.

* With 4,096 explicit names the saving exceeded the zero-size saving
  by 5,967,122 instructions. The full range was 5,942,317 to 6,020,952.
* With the same 4,096 functions, the saving was larger by 5,836,732 on
  explicit names than on ordinary names. The range was 5,823,739 to
  5,889,583. The sign also held across all runs at 16, 128 and 1,024.
* For object output neither walk visited a symbol. The 4,096-function
  difference in savings was −1,728, ranging from −2,605 to 35,957.
  Subtracting this control from the executable contrast left 5,838,460
  instructions, ranging from 5,787,782 to 5,892,188.

With ordinary names, adding functions already increases the number of
visits saved. At a fixed size, much more work can be shared with explicit
names. Other operations on the lists also depend on the names. These
differences cannot isolate a constant marginal cost per reuse. The
[separate timing study](../native/README.md) on the earlier revision
explains why we keep instruction savings and elapsed time distinct.
