# Can a borrowed chain retain the documentation in Rust #162859?

[Protocol](PLAN.md) · [Original 16 combinations](../../powerset/README.md) ·
[Borrow](borrow.patch) · [Tail](tail.patch) · [Input manifest](inputs.json) ·
[Build and test](evaluate.py) · [Calculations](../../src/reexport_results.py)

The measured choice depends on the workloads being protected.
The two members matching the most alerts, B and C, each match four.
They match different inputs. Protect only C's four at a 0.2% cap
and the unchanged merge is feasible. Include B's four and the least
change in the subset grid is to remove B. That also loses the middle
fragment in the documentation test. See [the checklist
analysis](../../powerset/results/protection.csv). This is the
motivation for retaining B and changing its implementation.

## Edits

In [PR #162543](https://github.com/rust-lang/rust/pull/162543),
the resolver starts keeping intermediate reexports. We change the
storage and append operations. The patches are based on Rust source
and distributed with [its MIT terms](../RUST-LICENSE-MIT.txt).

* The ordinary path already has a query result for all children of
  a module. Borrow takes a slice of a child's chain. The compiler
  enforces that the query context outlives the resolver's arena.
  For potentially short-lived ambiguous children, the edit copies
  every nonempty primary chain into the arena as before. The
  alternate declaration keeps its original treatment.
* Tail keeps the order of local imports, suppresses an empty append
  and uses the slice extension method of `SmallVec` for a nonempty
  external tail. This retains the ability to grow beyond two items.
* The joint candidate is called `together` in the tables. The build
  checks that [the transformations](rewrite.py) commute. It verifies
  both patch files against the original source, and checks the whole
  compiler tree before and after each build. The edited compilers stay
  outside the set of 16 combinations in the subset exercise.

## What the behavioral checks cover

The [examples](../../src/reexport_cases.py) supplement Rust's test
for issue [#81893](https://github.com/rust-lang/rust/issues/81893).
The upstream example has three crates, each adding one documentation
fragment. Its output must list one type with the right link and all
three fragments. In the new cases, from zero to six intermediate
crates reexport a type directly or under successive aliases. We also
compile two providers of an ambiguous glob import in both declaration
orders, with and without explicit resolution. The 14 programs need
52 compiler or documentation invocations per version. The inputs
were tried first on the unrelated #165760 merged toolchain to check
the harness. That trial does not enter these tables.

We check the generated link and text of each summary and compare
the exit status and stdout and stderr hashes of each step with the
corresponding steps on W. We retain the full page digest for audit.
HTML bytes outside the item table may contain other details, so we
do not require page byte equality. Expected compiler errors in the
ambiguous examples count as successes only when they occur on the
last step. A passing set of examples does not establish correctness
of other diagnostics or arbitrary code.

## Build correction before measurement

The first [implementation of Borrow](https://github.com/wtnlwtnl/kernsight-repair/blob/1efd9a7/rollups/repair/reexports/borrow.patch)
did not compile in the combined build. Rust rejected the lifetime in
four helpers taking generic `AsRef` or `AsMut` arguments (E0478 and the
corresponding method calls). We added the same `'tcx: 'ra` bound to
those four functions and regenerated the source digests. The compiler
still checks that every referenced slice lives long enough. No unsafe
conversion is involved. At this point only the two unmodified reference
versions had built. No instruction profiles of any edit or documentation
probe results from this trial were available. The workload menu, Tail
patch, tests and acceptance criteria did not change.

## Reproduction

From `rollups/` the following command checks retained observations.
It verifies the arguments and aggregates the original subset profiles
again before using those results.

```sh
KSR_ROLLUP=162859 python -S src/reexport_results.py
```

A fresh experiment requires a matching source build on Linux. Follow
the [subset setup](../../powerset/README.md) for #162859, using the
same absolute paths. The command below requires identical binaries for
W and W without B to reuse the original measurements. If rebuilding
elsewhere, repeat the subset study and use its `builds` and
`observations` directories under `original`. Select its location
using `--initial "$original"` in both commands. Retain every version's records.

```sh
export KSR_ROLLUP=162859
export PYTHONPATH=src:case:abi:mechanism:factorial:replication:powerset:repair/reexports
out=$(mktemp -d)
python repair/reexports/evaluate.py "$lab" "$out" --cores 0 1 2
python -S src/reexport_results.py --measured "$out" --output "$out/results"
```

The public observations are the default initial reference in both programs.
The evaluator uses up to two CPUs for building. The profile workers
use one CPU each, with a lock per configuration. The selection of the
six controls uses the original W results and should not be updated to
match new outcomes.

The profile positions are keyed by configuration and version. The
`cells` table includes medians and extrema for the new and reference
versions, with changes in basis points. In `decisions`, `control`
means the six selected keys, `alerts` means all 14 flagged increases,
and `protected` includes four other changes that decreased on the
service. The latter use W as the budget reference. An exact tie with
the upper limit passes. A positive `both` requires all costs in scope
and all prescribed examples to pass.
