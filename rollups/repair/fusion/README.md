# Can the compiler share a dependency scan?

[Protocol](PLAN.md) · [Production variant](fuse.patch) · [Untimed assertions](check.patch) ·
[Tree and command digests](inputs.json) · [Original study of 31 keys](../transfer/README.md)

These experiments follow up the cost of the Debug Hello executable
after Joint. The edit targets preparation for linking, a stage we
would miss if we tested object files alone. It applies to Rust
[6f1c7ee](https://github.com/rust-lang/rust/blob/6f1c7ee0ec0ea64802f4b7a184b63b7efb645b3b/compiler/rustc_codegen_ssa/src/back/linker.rs#L1625-L1803).
The [Rust MIT license](../RUST-LICENSE-MIT.txt) covers the Rust material.
Both the edits and their tests are research artifacts.

The [single patch against the merged Rust version](COMBINED.md) lets a reader inspect all six changed compiler files and verify the measured source without rebuilding any compiler.

## What changed on the five probes?

[Costs](results/fusion_probes.csv) · [Decisions](results/fusion_score.csv) ·
[Interaction](results/fusion_interaction.csv) · [Collected lists](results/fusion_matrix.csv) ·
[Tests against Joint](UI.md)

Fuse kept the four behaviors and passed all five caps relative to P at
0.2% for the executable design, even with the largest measured candidate
count and smallest parent count on each task. Switching the two Hello
tasks to object output led to two violations. The one-segment path,
outside the five, cost 0.301% more than on P. These are development
inputs. A user considering this patch should test a wider workload.

On Debug Hello the new code visited 2,346 symbols once in place of
two visits each. It reused only **one name**. In the separately built
checking compiler, the two ordered lists matched for all 18 crate
configurations. Four did no traversal and only nine ran both walks.
The dynamic library example reused 1,868 names. See the
[follow-up design](../scaling/PLAN.md) for a way to vary this quantity.

Sharing the scan saved 77,342 median instructions on W and 81,657 on
W without A. Across all observed pairings it saved at least 1,615
more instructions in the latter setting. It works in the absence of the
implicated change. This is evidence of compensation and does not
isolate the cost of A. On the optimized build the difference in
savings can have either sign.

## Returning to the service inputs

[All 58 configurations](results/walk_cells.csv) · [Alerts by use of the changed path](results/walk_strata.csv) ·
[Thresholds and commands](results/fusion_strata.csv) · [Untimed checks](WORKLOADS.md)

With the 0.2% cap over the local parent and medians of three runs,
the extra scan change recovered four previously failing tasks. Three
were Hello builds. The fourth, cell 522, passed despite saving only
0.091% of Joint. This is a different criterion from saving at least
0.2% of Joint, which eight tasks did.

| Panel | Programs | Within cap on W | On Joint | On Fuse | Recovered on all repeat pairs |
|---|---:|---:|---:|---:|---:|
| Original 31 | 16 | 5 | 22 | 24 | 1 |
| Other 27 | 8 | 0 | 24 | 26 | 2 |

The programs can overlap between panels. The added tasks all have A
as their only service match. Six configurations of `issue-58319`
and two of `unify-linearly` still exceeded the cap. In particular,
saving instructions relative to Joint on key 603 did not bring
that workload back within 0.2% of its parent. No confidence level
is attached to these ranges of recorded repeats.

The checking compiler completed all commands. On 15 of the original
31 and all 27 added tasks it reused names. Exactly these 42 asked
for link output from a binary. Of the remaining 16, 13 ran the
checks without reuse. Three never called the collector and supply
no evidence of equality. All 110 ordered lists compared were equal.

Seven of 42 reuse cases saved at least 0.2% of Joint on medians.
One of the other 16 saved that much too. Cell 282, the optimized
unchanged incremental `issue-46449` build, compared empty lists with
no visits and still saved 0.434%. In the other direction, none of
the 58 costs rose by at least 0.2% of Joint. Instrumentation, compiler
code generation and incremental state all limit attribution. A better
total alone cannot show that a workload benefited from sharing names.

## What is shared?

Rust constructs two lists per crate type. One specifies exports. The
other keeps symbols available at link time. In the common case each
list reads the same sequence of static dependencies in the same
order. For one symbol, let V mean that the level qualifies and the
crate is not compiler-builtins. Let U and I denote the `used` and
`rustc_std_internal_symbol` flags.

| Predicate in the original code | Action in the new scan |
| --- | --- |
| Ordinary exports enabled and V | Create the original export entry, then extend the export list with any aliases. Also reuse that entry's linker name when the link list is enabled. |
| Link list enabled and (V or U or I) without the previous case | Calculate the linker name with the original routine and append it only to the link list. |
| Otherwise | Neither list gains an entry for this visit. |

An ordinary entry stores `link_name` exactly when the linker name
differs from the exported `name`. Selecting `link_name` if present and
`name` otherwise recovers the same string. The kind also comes from
the same symbol. Extra aliases, allocator shims and the metadata name
still appear only in the export list. Overrides and procedural macros
retain their special rules. Full and cross-crate thin LTO, static
libraries and rlibs disable the link list as before.

For a fixed sequence of symbols the argument applies to each step
and hence to the two ordered lists. It assumes that evaluation of the
queries interleaved in the new order does not change their results.
The [finite test](../../tests/test_fusion.py) enumerates 256 combinations
in a model of one step. An independent compiler build also runs the
original loops on the same input and asserts equality of lengths,
ordered names, optional names and kinds. The extra logging occurs only
in that build. The check does not establish equivalence for all
targets, dependency graphs, diagnostics, incremental histories or
linkers.

The first instrumented build was rejected by the compiler (E0277).
Rust's internal LTO enumeration has no debug formatter. We changed
the logging code to name its four cases explicitly and recorded the
new checker hashes. This affected only the checker. The measured
patch, its three source trees and the list of checks did not change.

The [matrix](../../src/fusion_cases.py) includes both forms of the two
Hello commands. Twelve further invocations use `-Zno-link` to inspect
compiler work without a system linker, including two Windows targets,
a crate producing multiple outputs and four LTO settings. A request
can bypass the collectors. A row at position zero records a command
without a logged comparison. Count crate configurations separately
from invocations. Neither number measures independent projects.

## How to read the comparisons

* `fuse` is Joint with the shared walk. `walk-w` and `walk-z` use the
  same walk on W and W without A. Only `fuse` enters the new transfer
  comparison. The fourth build, `checked`, is never timed.
* [Profile analysis](../../src/fusion_results.py) uses W's paired
  observations in [the repair study](../observations/whole.json),
  from identical compiler binaries to A-111. P and Z-111 come from
  the [factorial study](../../factorial/README.md). The five-cap
  decision includes only rows marked `primary`. The shallow path
  is an additional check. In object mode only the two Hello commands
  change. The interaction is the absolute instruction saving with A
  minus the saving without A. A positive value indicates more work
  saved with A. This contrast is specific to a single background.
* [Workload analysis](../../src/fusion_transfer.py) retains the original
  31 keys. It adds all 27 remaining keys under the same budget.
  A binary link request means `rustc`, `--crate-type bin` and `link`
  among `--emit` outputs, as read from the recorded command.
  A library can request `link` and stay outside this stratum.
* In `fusion_cells.csv`, magnitudes in basis points are ratios of
  medians, with step extrema across observed repeats. In `range` mode
  each binary outcome must hold for **every** pairing. Thus a recovery
  at 20 requires even the lowest Joint count to exceed the highest
  P count by over 0.2%, and even the highest Fuse count to fit within
  0.2% of the lowest P count. The reverse defines a loss. Savings
  and increases of at least 0.2% relative to Joint include equality.
  Crossing the limit and delivering a reduction of this size are
  different events. No limit is a universal engineering standard.

## Which files are constant?

The recorded `sysroot` hash covers an entire installation, including
the compiler driver itself. Comparing it for equality between two
implementations would reject the intended change. The verifier takes
the [file inventory of W](whole-files.json), replaces only the driver's
digest with the one for each build, and checks that the reconstructed
full digest is exactly the recorded one. This holds fixed the two
executables and all 53 target library files for the three within-version
comparisons. The separately rebuilt parent has different target library
files. Comparisons to P represent whole installations.

## Reproduction

Run from `rollups/`. The checks of recorded observations need Python
alone. They write CSV tables in `repair/fusion/results/`.

```sh
python -S src/fusion_results.py
python -S src/fusion_transfer.py
python -S src/fusion_workloads.py
PYTHONPATH=src python -S -m unittest discover -s tests -p test_fusion.py
```

To gather new observations, first follow the [transfer procedure](../transfer/README.md)
through the five measurements with `out` and `PYTHONPATH` still set.
The [build program](replay.py) reuses this disposable working directory,
the same benchmark suite and installation paths. Run external builds
on an isolated machine. The example needs three allowed CPU IDs.
Keep outputs outside the repository.

```sh
export PYTHONPATH="$PYTHONPATH:repair/fusion"
d="$out/fusion"
mkdir -p "$d"
python repair/fusion/replay.py "$out/lab" "$d/profiles" "$d/builds" "$d/packs" \
  --archive "$out/test/bench.tgz" --build-cores 0 1 --profile-core 2
python repair/fusion/workloads.py freeze "$out/lab" "$d/profiles" "$d/checker"
taskset -c 2 python repair/transfer/measure_keys.py \
  "$out/test" "$out/builds" "$out/packs" "$d/observations" \
  --extend --labels parent whole joint
taskset -c 2 python repair/transfer/measure_keys.py \
  "$out/test" "$d/builds" "$d/packs" "$d/observations" \
  --extend --labels fuse
taskset -c 2 python repair/fusion/workloads.py check \
  "$out/test" "$d/profiles" "$d/checker" --output "$d/untimed"
python -S src/fusion_results.py --profiles "$d/profiles" --output "$d/tables"
python -S src/fusion_transfer.py --profiles "$d/profiles" --builds "$d/builds" \
  --observations "$d/observations" --initial-observations "$out/raw" \
  --initial-builds "$out/builds" --output "$d/tables"
python -S src/fusion_workloads.py --profiles "$d/profiles" --builds "$d/builds" \
  --observations "$d/observations" --initial-observations "$out/raw" \
  --initial-builds "$out/builds" --output "$d/tables" --untimed "$d/untimed"
```

The diagnostic analysis compares the new profiles with the distributed
measurements of the earlier backgrounds. For a new experiment on
a different host, rerun those backgrounds locally as well. Transfer
analysis accepts explicit paths to the prior snapshots and counts.

Mixing a new compiler with old counts from a different build invalidates
the comparison.

The [untimed audit](WORKLOADS.md) distinguishes a requested link from a
recorded visit. Freeze the stage-1 files before using that scratch
area for anything else. The [driver](workloads.py) checks the installation
against the record of the 16 earlier probes and activates the assertions
only for the last command, after any incremental warm-up. The offline
[audit](../../src/fusion_workloads.py) requires matching Cargo and
compiler arguments on the measured and checked compilations. In
`walk_cells.csv` each activation checks two ordered lists, including
empty lists. A `not_called` invocation reports zero comparisons,
a `no_reuse` invocation did compare lists and reused no name, and
`reuse` indicates at least one shared name. Failed requests retain their
status or failure category and cannot receive credit for any comparison.
The `all` group in `walk_strata.csv` includes the performance
outcomes of all configurations independently of assertion coverage.
