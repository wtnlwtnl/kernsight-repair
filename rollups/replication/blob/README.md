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

For limited storage, append `--arm build` to the measurement command
and finish this arm before continuing with `--arm ci` on the same CPU.
The CI phase only requires `"$bridge_lab" "$more/raw"` as positional
arguments. Both phases together produce the same design.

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

## Inspecting the byte-dependent costs

The [follow-up](LOOP.md) was motivated by two member traces and part
of the W trace. We logged the observation and prediction before looking
at the remaining machine code. This distinction matters since this
analysis follows the test of input size. We stored the relevant branch
targets relative to the symbol, mnemonics and small constant increments
in [the decoded records](loops/). To regenerate them on a system with
GNU binutils, tar with zstd support and the study Python environment,
start in `rollups/` with the packages of the [later rollup](../../controls/166613/).

```sh
export PYTHONPATH=src:case
out=$(mktemp -d)
python replication/blob/source.py "$out/sources" --output "$out/sources.csv"
cmp "$out/sources.csv" replication/blob/sources.csv
python replication/blob/decoder.py "$source_packs" "$out/decoded"
python -S src/loop_cost.py --records "$out/decoded" --output "$out/results"
```

`decoder.py` downloads pinned CI archives, checks their digests, extracts
the compiler driver to a temporary directory and runs `nm` and `objdump`
on that file. It does not run the compiler. The local binaries are checked
against the build records and need to be supplied separately. The study
used GNU binutils 2.44 on Linux x86-64. The recognizer reports every
direct backward branch in the named symbol and requires exactly one
candidate body. It counts a conditional back edge, requires no other
control transfer in the body and looks for a single positive advance
of 16 bytes. This is a check specific to this disassembly. A compiler can
emit a different loop or move the code into another function.

The [source records](sources.csv) give the public revisions, file
digests and line ranges for `ByteSymbol::intern`, `intern_byte_str` and
`intern_inner` in `compiler/rustc_span/src/symbol.rs`. We also record
the lockfile and its entries for `rustc-hash`. We compare the bytes of
each definition from its signature through the closing brace. We do not
infer that the rest of the build, its configuration, or a different
instantiation of inlined code must also be identical.

After seeing the traces we also examined a second label, table growth
in `Interner::intern_inner`. For each contrast we use the process with
the median total on each side and keep the same two processes across
all labels. Separate medians of per-function instructions could fail
to add up. `loop_costs` reports the contribution to the difference from
each label and all other work, alongside the range of contrasts
between repetitions. `loop_full` subtracts the empty-input contrast for
the original two files. A missing label is left blank.
