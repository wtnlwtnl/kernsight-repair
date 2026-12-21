# Do two matches point to different compiler changes?

[Protocol](PLAN.md) · [Size on a fixed graph](../metadata/README.md) ·
[Commands and observations](inspect_units.py) · [Offline analysis](../src/partition_results.py)

The weekly report on [Rust #165244](https://github.com/rust-lang/rust/pull/165244)
discusses two members. [#164484](https://github.com/rust-lang/rust/pull/164484)
matches 77 of 108 increases. Its metadata savings are checked separately.
[#163359](https://github.com/rust-lang/rust/pull/163359) matches 16. For
one of the latter, the
[developer's explanation](https://github.com/rust-lang/rust/pull/163359#issuecomment-6607356865)
makes a prediction about which program items the compiler optimizes
together. The same nine CI compiler archives are used in the two checks.
The metadata measurements concern different inputs and a different
quantity. A smaller file cannot explain a particular instruction count.

## Independent of the names assigned to units

The case is the optimized, full compilation of `serde_derive` 1.0.219
(cell 477). The records store SHA-256 digests of printed item names
and their code generation units. Duplicated names, items assigned to
several units and unassigned items are reported separately. Printed
names are a proxy for identity. We do not compare machine code.

For any two versions make a contingency table `n[i,j]`. An item must
occur exactly once and belong to exactly one unit on both sides. Count
it at the intersection of its old unit `i` and new unit `j`. Let `r` and
`c` be the row and column totals, and `f(a) = a (a - 1) / 2`. Then

* `sum f(n[i,j])` pairs stayed together.
* `sum f(r[i])` minus that count were separated.
* `sum f(c[j])` minus the same count were joined.
* All other pairs stayed apart.

A relabeling of the units on either side has no effect. One moved item
can change the status of many pairs. Counts are descriptive, with no
claim that the pairs form independent samples. The tests compare these
identities against direct enumeration on randomly generated small inputs.

## Offline calculation

From `rollups/` the following uses only the standard library.

```sh
python -S src/partition_results.py
PYTHONPATH=src python -S -m unittest discover -s tests -p test_partition.py
```

| File in `results/` | What to check |
|---|---|
| `partition_items.csv` | Printed lines, duplicated names and number of assignments for each diagnostic invocation |
| `partition_pairs.csv` | `pair` keeps names common to the two versions, `mode` uses every version measured at that setting and `all` intersects both settings |
| `partition_grid.csv` | Parent by merged units with the default setting and `mode` domain. Rank by decreasing group size, with ties broken by unit digest |
| `partition_runs.csv` | The unrounded instruction counts, within-compiler order and time intervals. No item printing in these runs |
| `partition_cost.csv` | 100 times the ratio of median counts minus 100, plus the two extreme pairings |
| `partition_contrast.csv` | Difference between the percentage changes in default and one-unit settings. Each endpoint combines opposing extremes |

In the figure a column permutation maximizes the displayed diagonal
sum. This is for legibility only. No pair counts depend on it. The
archived hit counts and instruction changes come from `results/cells.csv`
and `archive/instructions.csv.gz`, respectively, in the parent directory.
The size column uses the median check-mode result for the four named
dependencies in `results/metadata_changes.csv`.

## Obtaining new measurements

The runner downloads and executes CI compilers and external crates.
Use a fresh Linux x86-64 environment without credentials, read
[the prerequisites and limits](../replication/README.md) and ensure
that the scratch path permits execution. CI packages can expire.
The script requires matching package digests from the metadata
experiment. It never substitutes another release.

```sh
export PYTHONPATH=src:case:replication:partition
scratch=$(mktemp -d)
cpu=$(python -c 'import os; print(min(os.sched_getaffinity(0)))')
taskset -c "$cpu" python partition/inspect_units.py "$scratch/lab" "$scratch/observed"
python -S src/partition_results.py --observed "$scratch/observed" --output "$scratch/tables"
```

With `--versions` one can run selected identifiers, including `parent`.
Repeat on the same CPU and paths to resume exact partial records.
A complete score needs all nine versions. The first invocation acquires
the locked dependencies. The selected project command names the exact
benchmark version to distinguish it from a dependency. The compiler
arguments, overrides and printed item list are verified separately.
A one-unit override also changes optimization opportunities. It is a
sensitivity analysis of a proposed explanation for one configuration.
