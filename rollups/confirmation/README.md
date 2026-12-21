# Testing two first choices outside the complete panels

[Design](PLAN.md) · [Legacy benchmark decision](SERDE.md) ·
[Configurations and compiler versions](menu.csv) · [Benchmark hashes](inputs.json)

Three decisions in the original cohort have a nonzero range for the
one-probe contrast of review overlap against path order. These are the
only choices where filling missing service results could change the
bounds on the reported average difference. The next week has two
changed first choices, one of which is a known tie. We retained both.
These cases can show how a new measurement differs from the service
observations. A new result is never inserted into the service archive.

The [legacy benchmark audit](legacy.csv) removes the exact name
`serde-1.0.219-threads4`. Seven rollups have 24 flags using that name.
None of the seven have complete comparisons. Two become unflagged
after it is removed. The main complete panels, 31 positive count
and 8.46-point average gain do not change.

## Rebuild the evidence

From the study root run

```sh
python -S src/confirmation_inputs.py
python -S src/confirmation_results.py
```

The first command reconstructs the menu and the sensitivity from
the two independent archives. A blank `observed_r` or `observed_s` is
a missing service outcome for the first-choice version. The two prior
columns are flags on the different review parents, with a blank for
no comparison. The second command checks the controlled CI measurements,
per-process command lines, worker counts, versions, bench and binary
hashes and outputs the support, audit, key and event tables. It refuses
to summarize an incomplete event. All margins in these tables are basis
points. The fractions use the original number of flagged configurations.

## Optional collection

Use a fresh lab and the Linux prerequisites in [the replication
guide](../REPRODUCE.md). Choose one CPU in the allowed affinity list,
represented here by 4. Set `rustc` to an absolute path to a trusted
Rust compiler, used only for dependency resolution. In the normal mode
the runner checks downloads against the original record before using
the tools. The initial collection used `--record` to establish those
records. The cargo input tree and its package dependencies are pinned.

```sh
export PYTHONPATH=src:case:replication:confirmation
lab=$(mktemp -d)
out=$(mktemp -d)
taskset -c 4 python confirmation/bench.py "$lab" "$out" --prefetch "$rustc" --prepare-only
taskset -c 4 python confirmation/bench.py "$lab" "$out" --events 167563 167769 167414 161208
taskset -c 4 python confirmation/bench.py "$lab" "$out" --events 164609
python src/confirmation_results.py --observed "$out" --output "$out/results"
```

The last event is much larger than the others. The runner saves
individual repetitions in `.progress` files and checks the settings
on resumption. For partial results use `--partial` and a different
output folder. The order of versions within a rollup is a seeded
permutation. Each CI compiler is used once across all selected keys,
with the same paths, its own fresh build of dependencies for each key,
a fixed set of version controls and no network use by Cargo during
the experiment. Only compiler options and run metadata are released.
The retained measurements use the leaf process of each build.
