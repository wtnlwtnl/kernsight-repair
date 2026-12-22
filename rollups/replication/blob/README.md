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

## Three similar totals, three different operations

Each input file has 31,457,280 bytes at full size. The table starts
with the measured excess over the correct CI parent and subtracts the
same difference for two empty files. All costs below are instructions,
using the median total of three runs at each setting.

| Comparison | Binary only | ASCII only | Both | Largest positive contribution with both files |
|---|---:|---:|---:|---|
| #163108 added to the parent of #163111 | 3,939,082 | 7,106 | 3,928,895 | Byte interning, 3,932,155 |
| All of #163111 | 1,958,728 | 1,963,374 | 3,930,860 | Table growth, 3,932,128 |
| All of #166613 | 225 | 3,932,361 | 3,932,397 | String interning, 3,932,158 |

The first pair comes from **one** rollup. The original match persists
with both files present. Taking one file away gives a different
answer about where to look. On the third row not a single addition
matched the service alert. The adjusted excess on the local build
of the same source pair was only 319 instructions at full size.

The smallest maximum errors of the fixed predictions were 381,594
for the binary model on #163108, 370,325 for the two-file model on
#163111 and 237 for the text model on #166613. Only the last uses
the four corners instead of nine settings. For each of the first two,
the worst error was at 15 MiB of text and no binary data. Cachegrind
charged 373,350 of the first error to the unresolved label `???`.
The models do not describe all operations. The change to two-byte
text characters on #166613 raised the full-size difference by another
15,732,555 instructions, with no increase in file length.

The [input tables](../results/blob_deltas.csv), [second experiment](../results/merge_blob_deltas.csv)
and [attribution](../results/loop_full.csv) retain the unrounded
contrasts. Neither similarity in total cost nor a matching sign
establishes a shared mechanism.

### Which loops ran?

Using the [byte label alone](../results/loop_summary.csv) the count
prediction for adding the second 15 MiB of binary data on #163111
was exact on all five binaries and all three text lengths, across
all pairs of runs. Extending it down to zero on the six CI
binaries in #166613 missed by 31 to 34 instructions. Neither local
source build gave a simple byte loop by the same rule.

The [additional static predictions](../results/fragment_checks.csv)
were all indeterminate. The [18 execution traces](../results/position_summary.csv)
allowed us to distinguish the following cases.

* On #163111, from 15 to 30 MiB, every instruction in one of the
  five candidate table loops executed exactly 983,040 additional
  times, for either file separately. That loop had ten instructions
  on the parent and on #163108 and eleven on the rollup. The
  additional instruction was a `movabs`. The byte loop had ten,
  twelve and ten instructions, respectively. Its execution count
  grew with the binary file only. Two extra `mov` instructions per
  16 bytes in one file and one extra `movabs` per 16 bytes in both
  files can yield the same total.
* On #166613, the exact count test **failed** for both text loops
  from zero to 30 MiB. Every position ran 1,966,079 additional times,
  one fewer than predicted. From 15 to 30 MiB the supplementary
  test succeeded on both versions. The loop had ten instructions
  on the parent and twelve on the merged version. The two extra
  instructions times 1,966,079 account for the entire 3,932,158
  instruction change in this label.

The [per-candidate rows](../results/position_candidates.csv)
include the mnemonics and the smallest and largest change at any
instruction. Function definitions for the four interning routines
we checked were unchanged within each set of versions. The whole
Rust module was not always unchanged. The experiment localizes
executed work in specific binaries. It does not establish which
source edit changed machine code generation or how to repair it.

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
digests and line ranges for `ByteSymbol::intern`, `intern_byte_str`, `intern_str` and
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

## Two follow-ups to the byte loop

The [dated follow-ups](LOOP.md) separate the inspection of three labels.
The observed size curves motivated each of them. In the first
experiment we inspected `ByteSymbol::intern`. In the two additions
we inspected table growth during interning on #163111 and
`Interner::intern_str` on #166613. The [source comparisons](sources.csv)
also check the bytes of `intern_str`. In `loop_full`, `rest` uses the
two earlier labels and is undefined if either label is unavailable.
The later `remainder` subtracts every observed contrast among all
three functions. The `attributed` column gives how many were present.
A missing label does not imply that an operation costs nothing.

The direct-branch test for steps of 16 bytes failed to isolate a
unique routine and loop in any of the five additional images. In
the three versions on #163111, five loops in the table function
passed the test. In each #166613 string profile, a single label
corresponded to several symbol entries. [Decoding](fragment.py) keeps
an exact inventory of mangled function names, including `.cold`
fragments. The [static check](../../src/fragment_cost.py) leaves
those predictions blank, including when one body length would fit
the observed slope.

[Instruction-level checks](position.py) then used the Callgrind
tool in the same Valgrind installation. An absolute instruction
position would not be meaningful across builds. The script pairs
the original binary hash with its symbol table, verifies each code
fragment again, and maps each candidate to an ordered list of
instructions within that routine. Each position gets its own self
count. Calls may have a separate inclusive cost line, which must be
skipped. A position may occur in several blocks, whose counts must
then be summed. The reader checks aggregate counts against both
totals in the trace and the separate log. Only the counts of
interest, the totals, file digests and run identities are kept.

Recompute the additional tables with Python from `rollups/`.

```sh
python -S src/fragment_cost.py
python -S src/position_cost.py
```

For a new collection, supply the original laboratory for #163111
or a new private directory, and the laboratory for #166613 from
the [paired build comparison](../bridge/README.md). Use the latter
after the size experiment has finished. The Cargo versions differ
between rollups. Each command must agree with the previous
measurements for that rollup. Set the CPU to an available logical
CPU. The raw Callgrind file is temporary.

```sh
export PYTHONPATH=src:case:abi:mechanism:factorial:replication:confirmation:replication/blob
out=$(mktemp -d)
python replication/blob/fragment.py "$out/fragments"
python -S src/fragment_cost.py --records "$out/fragments" --output "$out/results"
taskset -c 0 python replication/blob/position.py 163111 "$lab1" "$out/positions"
export PYTHONPATH=$PYTHONPATH:powerset:replication/bridge KSR_ROLLUP=166613
taskset -c 0 python replication/blob/position.py 166613 "$lab2" "$out/positions"
python -S src/position_cost.py --directory "$out/positions" --output "$out/results"
```

Read [the position comparison](../../src/position_cost.py) by matching
the event, compiler role, operation and both file sizes. The criterion
is an exact per-instruction change over the specified contrast. The
nearest error is the minimum across loops of the maximum absolute
error across instructions. This descriptive quantity cannot turn an
approximate match into an exact one. In the text-only control the
byte loop has a predicted change of zero, with no length estimate.
