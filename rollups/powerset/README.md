# Full composition measurements on small rollups

[Worked example and verified decisions for Rust #162859](RESULTS.md)

The [main case](PLAN.md) and [two controls](../controls/PLAN.md)
exhaust the complete four-member panels with compiler Rust source
changes in every PR. Each has a separate source manifest, benchmark
menu, input digest list, tree audit and results. See
[the selection code](../src/quartets.py). The capital letters below
are local to each row in roster order.

| Rollup | A | B | C | D | Alert keys | Protected improvements | Directory |
|---|---|---|---|---|---:|---:|---|
| [162859](https://github.com/rust-lang/rust/pull/162859) | 162450 | 162543 | 162712 | 162747 | 14 | 4 | [powerset](.) |
| [164224](https://github.com/rust-lang/rust/pull/164224) | 163425 | 164074 | 164089 | 164150 | 4 | 0 | [controls/164224](../controls/164224/) |
| [166613](https://github.com/rust-lang/rust/pull/166613) | 165489 | 166248 | 166264 | 166492 | 4 | 0 | [controls/166613](../controls/166613/) |

For example `1011` removes B alone. The state `0000` is the original
parent and `1111` is the reconstructed rollup. `rebuild` is a second
build of the rollup excluded from optimization. The full patches
include test changes. The audit requires the all-present contents to
agree with the corresponding merged files. Each case uses a fixed
bootstrap, settings and suite snapshot within the experiment.

For #162859 the snapshots contain both compiler and documentation
tool. The two controls use only the compiler. See the [build scope
record](../controls/PLAN.md#build-scope-recorded-before-the-first-subset-build)
for why the standard library and compiler suffice there.

## Offline checks

From `rollups/` run

```sh
python src/quartets.py
for n in 162859 164224 166613
do
  KSR_ROLLUP=$n python src/powerset_results.py
done
```

The selector checks the complete cohort and recomputes each workload,
all isolated costs, signs and the effective tolerance from the published
archive. The scorer inspects every recorded variant, binary identity,
input, command, control setting and repeat. In #162859 it independently
checks the rendered documentation summaries. See [the scoring
rules](../DECISIONS.md), [projection bounds](../controls/ENVELOPE.md)
and [bisection replay](../controls/BISECT.md).

| Results in each `results/` | Interpretation |
|---|---|
| `builds`, `counts` | Source, executable and command references, run ranges and medians |
| `movements`, `pairs` | Cross-environment changes, rebuild drift and 32 one-member contrasts per input |
| `decisions`, `critical` | Exact minima, all ties, model errors and critical overhead for each version |
| `errors`, `prediction` | Point predictions, fit membership and common test errors |
| `search` | Best archival member, restoring members greedily, ddmin, cardinality search |
| `bisect_orders`, `bisect_summary` | Measured prefixes, rechecks, visited states, all 24 orders |
| `brackets`, `bracket_summary`, `interior`, `skipping`, `ordering` | Held-out intervals, error directions, measured and skipped choices |

In `decisions.csv`, `none` means no tested state passes and `0` means
the unmodified bundle passes. A threshold named `service` transfers
the largest unflagged integer increment as a fraction of its archived
base, without re-estimating local noise. `extra` counts falsely cleared
states and `missed` counts omitted feasible states. Local trial calls
are counts of distinct subsets. Query counts with six known endpoints
exclude those initial six. A new order, protected input or tolerance
does not give a new rollup.

## Rebuild one case

Use the [host requirements](../REPRODUCE.md). The steps below assume
three available CPU indices 0, 1 and 3. Choose disjoint sets on other
machines. Change the environment value for each case and always
use a new directory per case. The job reads data under the case
directory but stores every rebuild and profile outside the checkout.

```sh
export PYTHONPATH=src:case:abi:mechanism:factorial:replication:powerset
export KSR_ROLLUP=162859
temp=$(mktemp -d)
python powerset/pipeline.py "$temp/lab" "$temp/builds" "$temp/packs" \
  "$temp/observations" --build-cores 0 1 --profile-cores 3
python src/powerset_results.py --builds "$temp/builds" \
  --measured "$temp/observations" --output "$temp/results"
```

`revisions.py` downloads and verifies sources. `build_all.py` creates
frozen compiler packs. `measure_all.py` stages a pack in the same path
for that input, obtains Cargo's leaf invocation and profiles three fresh
executions. `pipeline.py` overlaps immutable profiles with the next build
and retries deferred measurements after building. Build order is a Gray
code. Version controls match the second condition of the
[CI repetitions](../replication/DETERMINISM.md). For incremental patches
we execute the initial full and unchanged builds and all preceding
patch steps before the profiled invocation, within a fresh incremental
directory. To resume, retain all directories including the packs and
rerun the same command. Never use a workspace from another case.

The rebuild requires upstream downloads, space for compiler toolchains
and an ordinary Linux development environment. It can take many hours.
You can validate the source manifests separately with
`python powerset/revisions.py "$temp/lab"` without compiling anything.
The public artifact contains the measurements and hashes, excluding the
Rust archive files, Cargo cache and executable packs.
## Removal comparisons

[The matched-background test](CONTEXT.md) uses only the originally
flagged inputs. For each such input `substitutions.csv` has all six
pairs of members in all four shared backgrounds. Positive `diff`
favors removing i. The values `least` and `most` use opposite observed
extrema. No reference value enters this comparison. In `removal_ranks.csv`
`first` gives all most expensive singletons and `last` gives all cheapest
single-deletion states, identified by the removed letter. Fields with
`strict_` require an outright win. A blank `match` means that no PR gave
an isolated upward flag in the archive. `removal_checks.csv` additionally
requires actual savings over W. `rank_summary.csv` keeps the cases
outside each tied leader's coverage separate. Only compare each such
row with its own denominator. The tests are included in
`src/powerset_results.py` and thus in each of the three normal runs.
