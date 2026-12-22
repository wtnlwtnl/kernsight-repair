# An alert on two large files

[Reason for the comparison](PLAN.md) · [CI panel](../small/README.md) ·
[Size settings](../../src/blob_inputs.py) · [Calculation](../../src/blob_results.py)

The changed Rust files in [#163108](https://github.com/rust-lang/rust/commit/64b75404f4c3eb32ff9f153255053e6623202969)
are in coherence checking and the trait solver. The test input
[includes two files](https://github.com/rust-lang/rustc-perf/blob/bdea34a4519f5e23bdcd651966219c3281ac534a/collector/compile-benchmarks/include-blob/src/main.rs)
of [the same length](https://github.com/rust-lang/rustc-perf/blob/bdea34a4519f5e23bdcd651966219c3281ac534a/collector/compile-benchmarks/include-blob/build.rs).
We ask which data need to be present to observe the additional
cost. The compiler command and Rust source stay fixed. These are
new measurements at variants of a single key.

## How to read the files

* `blob_counts` records counts for each compiler and input, with the
  earlier median for the unchanged full-size data. `b15-t30` means
  15 MiB binary and 30 MiB text. `utf8` has the same lengths as
  `b30-t30` but uses only U+00E9 for the text.
* `blob_deltas` reports the extra cost over P at the indicated
  setting and how much the extra cost changed relative to the specified
  reference. Both differences of medians and all-pair ranges are given.
  For `utf8` the reference is `b30-t30`. For all other rows it is
  `b0-t0`.
* `blob_models` applies only to the nine size pairs. The error is the
  largest absolute difference between an adjusted cost and its prediction
  on any of those pairs. The prediction has no fitted parameters.
* `blob_labels` assigns each change to the function labels recorded
  by Cachegrind. Choose the first run attaining the median total for
  each input and compiler. The ten largest changes in absolute value,
  or all nonzero ones if fewer, are shown separately. Rank zero is
  their complement and may include mutually offsetting effects. The
  rows sum to the change in the total. The untabulated counts remain in
  the observations.

To bound the worst error, fix one pair of measured counts on the
empty files. Each other pair of sizes can independently choose a repeat
for the parent and one for the member. Its smallest attainable absolute
error is attained by some such choice. Taking these choices on all inputs
attains the maximum of the individual minima. Minimize that number
over the possible empty-file pairs. For the other endpoint take maxima
throughout. A test compares both endpoints with exhaustive enumeration.
The endpoints need not contain the result from taking more measurements.

The profiles count instructions directly attributed to each Cachegrind
label. A label does not include its callees' instructions. Long labels
use a prefix and digest. In the summary we remove trailing Rust symbol
hashes and Rust crate disambiguators to reduce incidental label splits.
Unresolved symbols can share a label, and inlining can hide substantial
work in the caller. The profile checks the aggregate change. It does not
identify how a source edit led to a particular compiled instruction.

## Reproduce

Run `python -S src/blob_results.py` from the study root with Python
3.11 or later to recompute the tables. For a fresh measurement use the
[Linux setup](../../REPRODUCE.md) in an isolated environment, with one
allowed CPU, dedicated scratch space and separate output. The program
validates compiler downloads against the earlier archive, validates the
command and both original files, then replaces only those two files.
It runs the final nonincremental rustc command directly, so Cargo
does not regenerate the inputs during measurement.

```sh
export PYTHONPATH=src:case:replication
taskset -c 0 python replication/blob/run.py "$lab" "$profiles"
python -S src/blob_results.py --observed "$profiles" --output "$tables"
```

## A whole-merge alert without individual matches

[Separate development question](MERGE.md) · [Both compiler origins](../bridge/README.md)

Use the dedicated CI sandbox of #166613 after the comparisons.
Keep the source lab, the archived P and W packages from the subset study
and the matching data from both arms. Do not run other work in the CI
sandbox at the same time. As for the first study, the workload's build
script is executed. The two source compilers use the pinned LLVM library directory
from the source lab. CI binaries and source builds are paired with their
respective parents, never directly with one another.

```sh
export PYTHONPATH=powerset:src:case:abi:mechanism:factorial:replication:confirmation:replication/blob
export KSR_ROLLUP=166613
more=$(mktemp -d)
taskset -c 0 python replication/blob/merge.py "$bridge_lab" "$source_lab" \
  "$source_packs" "$more/raw"
python -S src/merge_blob.py --observed "$more/raw" --output "$more/results"
```

To compare against other locally regenerated triplicates use `--bridge`
and `--source` on both commands. The source directory should contain
`builds` and `observations`. Use the identical setup throughout. The
measurement order is pinned for each compiler by three independently
ordered blocks of the five inputs. The offline analysis checks that
normalizing only the parent directory of the output locations gives a
single compiler command, that the identity of every build matches its
earlier full-input run and that the sums by function agree with the
recorded totals. It also checks the corner grid separately from the
alternate encoding.
