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

## What recurred on the new machine?

All 17 flagged keys on the five rollups were measured on all four
revisions. This gives [68 triplicates](results/audit.csv) and 204
fresh processes. We used [one row per key](results/keys.csv) and
[one row per rollup](results/events.csv) at each margin and summary
statistic. A local match needs **both** the whole and the chosen
member to exceed the same parent by at least the specified margin.
R orders by review overlap and S by changed paths. The table uses
medians. The paired entries give R and S, in that order.

| Rollup | Service keys | Whole at 0.2% | Matches at 0.1% | Matches at 0.2% |
|---|---:|---:|---:|---:|
| #161208 | 4 | 1 | 3 / 0 | 0 / 0 |
| #164609 | 1 | 1 | 1 / 0 | 1 / 0 |
| #167414 | 8 | 3 | 0 / 0 | 0 / 0 |
| #167563 | 1 | 0 | 1 / 1 | 0 / 0 |
| #167769 | 3 | 2 | 0 / 0 | 0 / 0 |

On #164609, the original comparisons for both choices were missing.
For `image-0.25.6` the merge cost 0.424% more instructions than its
parent. The first choice by review (#164568) cost 0.416% more, and
the first by path (#164581) cost 0.055% less. Even the smallest R
versus largest parent count differed by 0.399%. This rollup supplies
the only difference at 0.2%. The same difference holds across all
repetitions. On #161208 only the median retained one whole-merge
increase. None survived that range requirement. Neither changed
choice in the following week supports an advantage at 0.2%. This
targeted sample does not estimate the policy's average benefit.
