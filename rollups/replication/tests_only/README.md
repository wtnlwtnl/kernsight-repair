# Can an apparent match recur for a tests-only build?

We checked each [selected member](../results/test_selection.csv) in
a complete panel. Git object IDs outside `tests/` agreed with its
parent. All 12 members had at least one match according to the service.
Following the [plan](PLAN.md), we took the cheapest matching configuration
per member. The 12 cases share 11 rollups and cover five benchmarks.
Three rollup–configuration pairs had already been selected in the
[separate experiment](../ALIGNMENT.md). We recollected all counts here.

For each margin the numerator requires **both** the test-only build T
and the whole W to exceed the common parent P on that input. At zero we
require a strict increase. The range check compares the smallest T and
the smallest W to the largest P out of three runs per version.

| Margin | Archive | Fresh medians | Fresh ranges | Fresh ranges without `include-blob` |
|---|---:|---:|---:|---:|
| Greater than zero | 12/12 | 6/12 | 5/12 | 3/4 |
| 0.1% | 11/12 | 5/12 | 4/12 | 2/4 |
| 0.2% | 5/12 | 3/12 | 3/12 | 1/4 |
| 0.5% | 0/12 | 0/12 | 0/12 | 0/4 |

The three 0.2% cases also cleared that margin in the archive.

| Rollup | T | Input | Local median T vs P | W vs P |
|---|---|---|---:|---:|
| #163661 | #163651 | `include-blob` check | +0.438% | +0.439% |
| #166004 | #165919 | `include-blob` check | +0.464% | +0.468% |
| #166924 | #166735 | `ctfe-stress-5` opt | +0.338% | +0.373% |

These observations are selected for a match. In particular, **3/12 cannot
be read as the chance of a false positive**. The two comparisons still
share the same reference. Even though a particular apparatus reproduces
the difference, the result does not by itself implicate an edit to
compiler logic. The archived comparisons used the service's own rule
for selection. The margins above were imposed afterwards.

## Check or recollect

From `rollups/` run `python -S src/control_repeats.py`. It reads the
[observations](observations), regenerates the selection and order, checks
the 34 CI versions, commands and task identities and computes the
[task values](../results/test_tasks.csv), [margins](../results/test_detail.csv)
and [counts](../results/test_summary.csv). `bp` is in basis points.
`both` requires both comparisons in one setting and `in_both` also
requires those two in the archive. P and W are shared for the two T
versions in #164322. This gives 34 × 3 = 102 instrumented processes.

Fresh measurements need the environment in the [parent guide](../README.md).
Use its prefetch step and a separate scratch directory on a Linux machine
with the pinned CI binaries still available. Each invocation executes
downloaded compiler binaries and benchmark build scripts. Use a disposable
unprivileged environment. For example, after choosing one allowed `cpu`
and preparing `$temp/lab` in that guide, run

```sh
export PYTHONPATH=src:case:abi:mechanism:factorial:replication
taskset -c "$cpu" python replication/tests_only_runner.py "$temp/lab" "$temp/test-rows"
python -S src/control_repeats.py --observed "$temp/test-rows" --output "$temp/test-results"
```

The runner compares to known archive hashes by default. Compiler build IDs
and order are preserved. A fresh machine need not reproduce individual
counts or conclusions.
### Can we isolate the component responsible?

In a [follow-up](CROSS.md) the two original installations ran
in four pairs, confirming the previous three clear contrasts. None
of the eight attempts to exchange unmodified target libraries
passed the compiler's version check. The resulting missing
measurements limit the interpretation of these pairs.
