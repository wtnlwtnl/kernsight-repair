# Testing the candidate compiler with Rust's UI harness

[Scope and amendments](PLAN.md) · [Source inventory](inputs.json) ·
[Invocation](upstream.py) · [Pairing and checks](../../src/ui_results.py) ·
[Additional run-pass tests](RUNTIME.md)

This check compares the compiler from the complete merge (Whole) with
the one containing the subsequent symbol implementation, a change to
lookahead and a change to the bookkeeping of field reads (Joint). Both
use the tests, expected files, Cargo lock and unmodified `compiletest`
from the merged revision. We use the same immutable compilers as in the
[workload comparison](../transfer/README.md). Keep these results separate
from the direct parser and diagnostic checks. The inputs overlap.

## What changed when the harness could see the library?

Whole is the merged compiler. Joint uses the upstream symbol replacement,
the parser lookahead edit and the dead-code scan edit. No test changed
status between the two compilers in either 2,148-revision condition.
The archived failure output digests also match in both conditions.

| Harness setup | Revisions per compiler | Passed | Failed | Ignored | New failures on Joint |
|---|---:|---:|---:|---:|---:|
| [No standard library link, execution disabled](results/summary.csv) | 2,148 | 2,087 | 50 | 11 | 0 |
| [Standard library linked, execution disabled](results/summary_linked.csv) | 2,148 | 2,115 | 22 | 11 | 0 |
| [Unconditional run-fail cases, auto, linked](results/runtime_linked.csv) | 21 | 21 | 0 | 0 | 0 |
| [Edition controls, auto, linked](results/editions_linked.csv) | 4 | 4 | 0 | 0 | 0 |
| [Run-pass cases, auto, linked](results/run_pass_summary.csv) | 205 | 205 | 0 | 0 | 0 |

The last three rows revisit cases in the first two. The
[paired condition counts](results/conditions.csv) show that 28 failures
became passes with the library path change alone. All 22 remaining
failures were among the 25 cases in the next two rows. With automatic
execution enabled, all 25 passed with either library layout. The 11
ignored revisions remain outside the evidence for equivalence. The last
row comes from a separate [execution check](RUNTIME.md). There was no
single run with all tests enabled, and the harness can ignore tests
or interpret expected failures as success. See the
[per-revision records](results/cases_linked.csv).

## Denominators and decisions

We select 2,110 Rust files. The harness skips an entire directory of
six files under `imports/issue-26873-multifile`. The 2,104 files it
discovers expand to 2,148 cases because one file can declare several
test revisions. A case can pass, fail or be ignored. A change from
ignored to failed counts as a new failure. A compiler error can be the
expected behavior for a passing test.

The first condition disables execution of compiled test programs. The
second repeats the same suite with the standard library source link in
the sysroot. That link can change both locations and excerpts in errors.
With each layout a separate check enables execution for two fixed lists.
These contain 20 files with unconditional `run-fail` directives and two
files with edition-dependent directives. They give 21 and four cases.
Some revisions ask for a compile-time error. Success in the second check
does not imply that 25 programs ran. It also does not change the original
test status. The [plan](PLAN.md) records which failures we had already
seen on Whole when we chose each control.

The command below needs Python 3.11 or later and the released data. It
compiles nothing.

```sh
python -S src/ui_results.py
```

* `cases_by_revision.csv` and `cases_linked.csv` compare the compilers by
  file and revision, before and after linking the library sources.
  `failure_output` compares hashes of the two JSON fields `stdout` and
  `message` from failures common to the two compilers. We retain the
  digest of their Python string representation, without sanitizing the
  diagnostic before hashing it. Compiler paths or text formatting can
  change this comparison. The raw host diagnostics are not distributed.
* `summary.csv` and `summary_linked.csv` give the corresponding totals
  and results by directory. `path_changes.csv` gives all off-diagonal
  transitions for the two layouts within compiler.
* `runtime.csv`, `runtime_linked.csv`, `editions.csv` and
  `editions_linked.csv` pair both settings of the execution flag on
  the fixed subsets. `conditions.csv` is a descriptive cross-tabulation.
  It joins all four conditions by revision and explicitly marks cases
  outside these subsets as `not_run`. Each case contributes once per
  compiler. The table can detect a set of failures of the expected size
  but with the wrong case identities.

## Rebuilding and running

Work inside `rollups/` in an isolated Linux environment without personal
credentials. Review the external source, build tools, procedural macros
and auxiliary crates before running. The two execution controls also
run selected test programs. The scripts neither modify nor bless
upstream expectations. Use the [transfer setup](../transfer/README.md)
to prepare `out`, including the disposable `lab`, `builds` and `packs`.
Paths must be absolute. Finish any compiler builds using that lab before
restoring the source tree for this procedure.

```sh
export PYTHONPATH=src:case:abi:mechanism:factorial:replication:repair:repair/transfer
python -c 'from pathlib import Path
import sys
from trees import select
print(select(Path(sys.argv[1]), "A-111")["tree"])' "$out/lab"
source_dir="$out/lab/source"
stage0="$source_dir/build/x86_64-unknown-linux-gnu/stage0"
ui="$out/ui"
mkdir -p "$ui/home"
(
  cd "$source_dir" || exit
  env -i PATH=/usr/bin:/bin LC_ALL=C HOME="$ui/home" \
    RUSTC="$stage0/bin/rustc" CARGO_HOME="$ui/cargo" \
    CARGO_TARGET_DIR="$ui/target" CARGO_PROFILE_DEV_DEBUG=0 \
    CARGO_INCREMENTAL=0 CARGO_HTTP_MULTIPLEXING=false \
    "$stage0/bin/cargo" build --locked --bin compiletest -p compiletest -j1
)
```

The build may need access to crates.io. The suite runs with offline
Cargo, one harness thread, an exact filter, a fresh working tree per
batch, and a fresh extracted sysroot per compiler and condition. The
stage, target, host flags and tool paths are specified in
[command](../../src/ui_results.py). The controls check SHA-256 digests
of every selected test source before enabling execution.

```sh
run_ui_subset() {
    local folder=$1
    shift
    python repair/ui/upstream.py "$out/lab" "$out/builds" "$out/packs" \
        "$ui/target/debug/compiletest" "$ui/scratch" "$ui/$folder" "$@"
}

for compiler in whole joint; do
    for directory in observations linked; do
        layout=()
        if [ "$directory" = linked ]; then layout=(--rust-src); fi
        run_ui_subset "$directory" --labels "$compiler" "${layout[@]}" || exit
        run_ui_subset "$directory" --labels "$compiler" "${layout[@]}" --panic-controls || exit
        run_ui_subset "$directory" --labels "$compiler" "${layout[@]}" --edition-controls || exit
    done
done
python -S src/ui_results.py --observed "$ui/observations" --linked "$ui/linked" \
    --builds "$out/builds" --output "$ui/tables"
```

Use Bash for the array and function above. Only the gzip records are
inputs to the scorer. A local `.raw` file for a failed batch can contain
machine paths. Keep it private. For an interrupted run, resume from
the previous complete batches with a fresh scratch folder and the
same builds, driver, input and output directories.
