# Replaying published performance changes

This supplementary test transfers a fixed paired verification rule to code changes
from real repositories. It cannot measure automatic patch generation. It is a
function-level adaptation, not an execution of the GSO leaderboard harness.

We identified eight cases in the [GSO index](https://huggingface.co/datasets/gso-bench/gso/tree/c2e4f1a58427cccd15e0e542f136bd204fb19284)
with a local CPU workload and a Python routine that can be extracted without
building a C/C++ extension per revision. This is a purposive sample. The list,
first-parent SHAs and file hashes were fixed before timing. No cases will be
removed based on speedup. Use the same installed libraries for the unmodified
routine bodies, no file-level initialization, decorators or process-global patches.
Report compatibility bindings and distinguish an unsuitable / failed replay from
a correct but unhelpful edit. Original repositories retain their own licences.

For each revision pair use distinct reproducible inputs on the performance path.
The decision sees ten randomized timing pairs. A second independent set of ten
pairs checks repeatability. Mark output changes, abstentions, time savings and
whether a fresh sample agrees. An unchanged-code A/A control for the same
operation probes false acceptance. The absolute health target for these isolated
edits is derived from separate reference calls to the slow version. This measures
patch screening, separately from incident detection and end-to-end recovery.
Do not count calls, repetitions or two runs of one PR as independent patches.

## Fixed configuration

Use Python 3.12, pandas 2.2.3, NumPy 2.3.5, one BLAS thread. For each of five
shuffled repetitions of each change, warm both functions twice, then set a loose
absolute cap at 1.5 times the median of five separate base calls. Take ten new
pairs each for screening, confirmation and an unchanged A/A control. The same
cap applies to all three. Each pair gets two separately constructed inputs
using the same seed. Generation, comparison and garbage collection between
calls are outside the timed regions. The ordinary Python garbage collector is
left on during each call. The outcome concerns time to return the function
result. It does not measure downstream cost or equivalence of memory sharing.

| Commit | Tested path | One generated input |
|---|---|---|
| 235113e | DataFrame.duplicated | 100,000 rows, 3 columns, subset of one |
| 2540554 | structured_to_unstructured | 80,000 padded records, 3 int32 fields |
| 65bca65 | NDFrame._find_valid_index + find_valid_index | 16,000 rows, 4 nullable float columns, missing tail |
| 7ff7ec7 | array_equal | distinct identical int64 arrays, 100,000 items, equal_nan enabled |
| 9a6c8f0 | dict_to_mgr | 40 named columns of 32 integers, explicit column order |
| 9d6d587 | MultiIndex.get_locs and indexing helpers | 1,000 × 100 product, 40 adjacent outer keys |
| cedba62 | in1d used by isin | 50,000 queries, 3,000 values, integer domain of 5,000 |
| d377cc9 | SeriesGroupBy.nunique | 100,000 items in 1,000 groups |

GSO labels d377cc9 with the DataFrame API. We extract the changed Series
implementation. The benchmark uses shared host-library dependencies including
a pandas Index binding for the obsolete Int64Index and a block manager in both
dict constructors. Source bytes come only from the specified upstream commits.
We check the manifest and source hashes before compiling any selected definition.
Do this in a clean virtual environment only after reviewing the trusted code.
This mechanism provides provenance, **no isolation** for untrusted code.

```bash
python scripts/replay_functions.py --fetch --check-only
python scripts/replay_functions.py --out runs/functions
```
