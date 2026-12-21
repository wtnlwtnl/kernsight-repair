# Does one additional comparison per positive rollup survive remeasurement?

[Task selection](PLAN.md) · [Two version controls](DETERMINISM.md) ·
[Selected keys and revisions](cases.csv) · [Benchmark digests](inputs.json)

These are four official compiler binaries per event. P is the parent,
W is the whole merge, A is a best member, and B is the first member
that matches the chosen key outside A. A and B denote compilers built
with just that PR on top of P. The task selection favors inexpensive
keys. The archived margins are selected on the outcome.

## Verify the released experiment

From `rollups/` run

```sh
temp=$(mktemp -d)
PYTHONPATH=src python replication/select_cases.py --output "$temp/cases.csv"
cmp "$temp/cases.csv" replication/cases.csv
python src/transport.py
```

The scorer checks the revisions, archive and input hashes, option lists,
tools, condition, execution order and repetitions. Its outputs include
per-process ranges in `results/tasks.csv`, event contrasts at each margin
in `results/comparisons.csv`, denominators in `results/summary.csv` and
paired decisions in `results/agreement.csv`. In the latter, `p10` counts
events passing in the original setting only, `p01` in the controlled
setting only. At zero margin a strict increase is required. Positive
margins are inclusive, always relative to the right operand. One basis
point is one hundredth of a percentage point.

## New measurements

See [host requirements](../REPRODUCE.md). The example uses one allowed
logical CPU and an existing native compiler for Cargo dependency discovery
only. Supply the path of a real Linux rustc binary if the ordinary `rustc`
is a rustup shim that needs a separate environment. Use a fresh path on
an executable volume. The checked-in manifests are used as locks.

```sh
export PYTHONPATH=src:case
temp=$(mktemp -d)
cpu=$(python -c 'import os; print(min(os.sched_getaffinity(0)))')
python replication/prefetch.py "$temp/lab" "$(rustup which rustc)"
taskset -c "$cpu" python replication/runner.py "$temp/lab" "$temp/base" \
  --controlled "$temp/fixed" --strict
python src/transport.py --observed "$temp/base" --controlled "$temp/fixed" \
  --output "$temp/tables"
```

To test a single full, dependency-free workload, add `--only 165760`
to the runner and `--partial` to the scorer. Inputs are acquired once
and checked against the benchmark digests. The prefetch stage uses
`cargo fetch --locked`. We added this step after dependency retrieval
failed for #162631 and #162859. The runner resumes completed roles while
retaining already successful measurements. `--record` was used only to
collect initial hashes. Do not use it for replication.

The two measurements for a given binary use fresh target and measurement
directories at the same paths. The first condition uses the ordinary
version strings. The second sets both version variables in
[DETERMINISM.md](DETERMINISM.md). The first comparison on a few early
binaries preceded the addition of this control. The runner archives the
hashes of both toolchain components and the exact arguments with a
normalized root. It never publishes Cargo's environment. Cachegrind
counts instruction references in the final rustc or rustdoc process.
Dependencies, the warm-up, patching, Cargo and separate linker processes
are outside this count. Incremental patched jobs here apply the first
println patch after the warm-up. The small source studies additionally
execute the unchanged step and any earlier patch in the local sequence.

Use the observed contrasts as a portability test. Shared source snapshots,
wrapper options and instrumentation can all differ from the public service.
A repeated sign is much weaker evidence than a repeated relevance decision.
