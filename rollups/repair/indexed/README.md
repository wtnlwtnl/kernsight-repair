# A later implementation of the same dead-code scan

[Initial plan](PLAN.md) · [Follow-up](CONTEXT.md) ·
[Public history analysis](../../src/indexed_history.py) · [Comparison driver](paired.py) ·
[Inputs](inputs.json) · [Profile analysis](../../src/indexed_results.py)

The data structure idea is shared with an earlier Rust change.
[PR #166264](https://github.com/rust-lang/rust/pull/166264) was opened
on 20 November 2026 and integrated with three other changes on 26
November in [#166613](https://github.com/rust-lang/rust/pull/166613).
It records the strongest visit for each definition in an indexed vector
and keeps per-site entries in a map. [Split](../liveness/README.md) uses
two growable bit sets and keeps the original set of tuples for visits
that have a site. Both separate the common case from visits that must
credit a specific field read. Rust's PR already discusses the two
workloads used in the earlier transfer comparison.

## Does the later change line up with the earlier alerts?

[The figure on the later change](../../figures.html)
uses the public archive. The numbers refer to alert configurations.
The earlier member #164217, called B in #165760, changed field-read
tracking. We classified each earlier increase by whether applying
B alone had also produced an increase on its own batch parent.

| At the later comparison | Earlier B match | All other earlier alerts |
| --- | ---: | ---: |
| Total | 35 | 123 |
| Down at #166264 | 17 of 28 observed | 1 of 70 observed |
| Down at #166264 by at least 0.2% | 15 of 28 | 0 of 70 |
| Down at #166613 | 27 of 29 observed | 11 of 120 observed |
| Down at #166613 by at least 0.2% | 23 of 29 | 11 of 120 |

The old and new parent commits differ. We ask about directions
relative to each change's own parent. We do not subtract counts across
dates. The table compares exact names, versions, profiles, scenarios,
targets, backends and thread counts. Workload content can change while
a key remains the same.

* The [key list](results/later_cells.csv) and [counts](results/later_summary.csv)
  distinguish the four B matches with a match to #165458 as well.
  None of those four was available later for the isolated change.
  The other 31 include one key also matched by #163992.
* [Observation status](results/later_missing.csv) shows why keys are
  missing. Out of 158 earlier alerts, 51 have only a later batch
  comparison and nine are absent from both later comparisons. No
  isolated observation was lost to the parent-count check in this case.
  Assigning missing outcomes in opposite directions gives
  [bounds](results/later_bounds.csv) from 4.67 to 67.76 percentage
  points on the isolated rate difference. At the additional 0.2% floor
  they span −0.23 to 62.86 points.
* [By name](results/later_names.csv), nine of 17 isolated decreases
  in the first group are on `unused-warnings`. The seven benchmark
  names with observations on both sides give [equally weighted
  fractions](results/later_weighting.csv) of 44.8% and 14.3%. Without
  this one name, 35.6% and 16.7% remain. Equal weighting does not
  balance profiles and scenarios within a name.
* All 98 configurations in the isolated comparison have measurements
  for all four later members. The [other three changes](results/later_context.csv)
  also show decreases, on 2, 5 and 1 of the same 28 B matches.
  They may have real effects. The comparison concerns selected
  maintenance events, with no assumption about a developer's motives.

## Why move Split forward?

Calling `tcx.definitions()` at the older revision would demand completion
of a query that includes these checks. The later revision uses a
different query dependency. We therefore leave the upstream edit
untouched and adjust a single line of unchanged patch context to build
Split at the later revision. The driver verifies that all inserted and
removed lines are identical. Source archives and diff digests are the
[ones used for the four-member study](../../controls/166613/resources.json).
The compiler change in [commit 0ba1f5b](https://github.com/rust-lang/rust/commit/0ba1f5b38796b59ff0bac4d315604b7167e62cf2)
is C in this later rollup. The letters are local to each rollup.

| Background | Neither | Indexed | Split |
| --- | --- | --- | --- |
| Parent | 0000 | 0010 | split-p |
| With the three other members | 1101 | 1111 | split-w |

The nine earlier inputs come from rustc-perf `bdea34a`, retaining the
same bytes used in [the original experiment](../transfer/inputs.json).
The source of `issue-58319` was missing from the later benchmark
snapshot. `unused-warnings` was byte-identical there. The four
`include-blob` tasks are from [the later menu](../../controls/166613/menu.csv)
at `e32072d`. For these we reuse the 16 available compiler-by-task
records, adding the two Split builds. This gives 62 new triplicates
and 16 reused ones. We never replace an observation with a more
favorable repeat. The commands are identical across all six versions
of any input. Keep the 13 configurations and the three names separate.

The 244 diagnostic files are the later `tests/ui` sources selected
by the file-name rule in the [original scan exercise](../liveness/spot.py).
They are compiled to metadata, outside the full Rust test harness.
Compare exit status, standard output and standard error on the same
inputs. Compare tool failures explicitly. The expected diagnostic for
the unchanged field-read example is checked separately.

## Comparison on the same source and commands

[Build and command counts](extension/results/scan_counts.csv) ·
[Every contrast](extension/results/scan_changes.csv) ·
[Across both backgrounds](extension/results/scan_span.csv) ·
[Diagnostic status and output](extension/results/scan_tests.csv)

For each compiler and configuration we take the median of three
instruction counts. Below we give the smallest and largest reduction
over the configurations and both backgrounds. A negative saving
indicates an increase. The CSV files express cost changes in basis
points, so the table negates them and divides by 100.

| Program | Configurations | Upstream saving | Split saving |
| --- | ---: | ---: | ---: |
| `unused-warnings` | 3 | 0.624% to 0.642% | 0.579% to 0.595% |
| `issue-58319` | 6 | 0.035% to 0.065% | 0.019% to 0.061% |
| `include-blob` | 4 | −0.0033% to 0.0023% | −0.0006% to 0.0003% |

Only the three `unused-warnings` tasks exceeded a saving of 0.2%.
For each of these tasks on both backgrounds, the upstream optimization
also outperformed Split over all pairings of observed runs. Split
cost between 0.039% and 0.048% more. Neither implementation has an
advantage as large as 0.2% over the other on any input.

Every compiler returned the same expected field-read witness. On
244 files the six compilers returned the same status and output
digests for each file. Each accepted 108, with no crashes.
Inputs intended to elicit diagnostics can legitimately be rejected.
This check cannot establish equivalence for other programs.

We would keep the existing upstream scan. The residual cost on the
six configurations of `issue-58319` motivates the separate
[comparison of how field reads are recorded](../sites/PLAN.md).

## Reproduction

The first program below only needs the public archive and selection
tables. The second scores the local records. Both run without a Rust
installation.

```sh
python -S src/indexed_history.py
python -S src/indexed_results.py
```

For fresh measurements use a separate environment. Complete the
[#166613 source exercise](../../powerset/README.md) first. Keep its
disposable source directory, all compiler packages and build records.
From `rollups/` run the commands below with available CPU IDs. Set
`lab`, `builds` and `packs` to those previous locations. Put `out`
outside the repository.

```sh
export KSR_ROLLUP=166613
export PYTHONPATH=src:case:abi:mechanism:factorial:replication:repair:powerset
out=$(mktemp -d)
python repair/indexed/paired.py "$lab" "$builds" "$packs" "$out" --cores 0 1
python -S src/indexed_results.py --measurements "$out" \
    --original "$old" --output "$out/results"
```

The directory `old` must contain `builds/` and `observations/` from
the preceding four-member experiment. Reuse the same compiler packages
for both. The benchmark source can be supplied with `--earlier-suite`.
The edited compiler snapshots count only toward this separate
comparison. They do not alter the subset menu.
