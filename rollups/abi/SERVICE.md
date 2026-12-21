# Does the production trace show the same query change?

Follow-up specified on 21 December 2026 UTC after the original ABI
exercise, while [output mode](OUTPUT.md) runs are in progress. No
self-profile for these builds has yet been requested from the service
for this check. The local Cachegrind contrasts and local provider counts
are already known. We ask whether a diagnostic from local binaries is
also visible on the public benchmarking system. This is a targeted
check in a selected incident, not a prevalence estimate.

* Use all nine compiler versions in [the ABI study](README.md), the same
  six transitions and full builds of `helloworld` in debug and opt.
  Retain full check as a negative control with no executable. Use the
  archived x86_64 Linux LLVM key with one front-end thread.
* Request a separate profile per version and setting. First establish
  availability for the initial parent and the isolated change on debug.
  If both are missing, inspect opt and check on the same pair, then stop
  if nothing is available. Keep missing profiles separate from profiles
  that do not list the query. Do not fill either with zero.
* Use the cache misses, hits and invocation count of
  `fn_abi_of_instance_raw`. A change in misses in the original and
  opposite change at the revert in both executable modes with little or
  no change in check or in the replacement would support a query-based
  mechanism. Disagreement limits transport. The precise increments
  need not match our local executions because the programs, flags and
  compiler build options differ. The service query measures differ
  from local event counts. Ignore noisy duration fields. No search
  across queries or benchmarks. Do not assume that the trace and
  service instruction count come from the same repetition.

The [API](https://github.com/rust-lang/rustc-perf/blob/bdea34a4519f5e23bdcd651966219c3281ac534a/site/src/api.rs)
describes the fields. Its [handler](https://github.com/rust-lang/rustc-perf/blob/bdea34a4519f5e23bdcd651966219c3281ac534a/site/src/request_handlers/self_profile.rs)
selects a profile for the requested key. These endpoints can change.
Retrieval should be serial and infrequent. Use the frozen records for
replication.

## Amendment after just the parent debug pilot

At 16:18 UTC the parent debug profile (retrieved at 16:18:17 UTC)
listed no raw query. Inspection of names in that profile showed 19
misses and 26 hits for `fn_abi_of_instance_no_deduced_attrs`. Both
queries were already counted in [the local study](../results/abi_queries.csv).
The [compiler source](https://github.com/rust-lang/rust/blob/6f1c7ee0ec0ea64802f4b7a184b63b7efb645b3b/compiler/rustc_middle/src/ty/mod.rs#L2374-L2385)
selects raw for optimized non-incremental compilations and otherwise
uses the second query directly. The
[raw implementation](https://github.com/rust-lang/rust/blob/6f1c7ee0ec0ea64802f4b7a184b63b7efb645b3b/compiler/rustc_ty_utils/src/abi.rs#L298-L309)
also calls the second query. Before fetching any other build, add
the second count for all combinations. Focus on raw for opt and the
second count for debug. Show each separately, never add them. If both
queries are unlisted throughout check, this is consistent with a lack of
ABI work there but provides no numerical zero comparison.

## Results and checks

There are [24 usable profiles and three missing](profiles.json) for nine
compilers. The isolated #165881 on the later parent lacks an artifact
in the service in all three modes. The trial for the same PR on a
different parent is measured. The former has no archive instruction
comparison either. Do not substitute one for the other.

| Transition | Debug change | Misses, basic | Optimized change | Misses, raw |
|---|---:|---:|---:|---:|
| Original member | +0.680% | 19 → 33 | +1.166% | 12 → 26 |
| Whole rollup | +0.691% | 19 → 33 | +1.180% | 12 → 26 |
| Reversion | −0.566% | 33 → 19 | −0.940% | 26 → 12 |
| Trial | +0.001% | 19 → 19 | −0.003% | 12 → 12 |
| Later member | missing | missing | missing | missing |
| Later rollup | +0.029% | 19 → 19 | +0.024% | 12 → 12 |

Changes compare the archived instruction counts for the two versions
at each transition. They can differ substantially from the local runs.
The optimized profiles listed both queries with equal miss counts. The
debug ones listed just the basic query defined above. None of the eight
available check-mode profiles listed either query. None of the five
available check-mode instruction changes was flagged. See all
[18 comparisons, with raw counts and missing values](../results/service_queries.csv).
These observations support the local interpretation on another system.
They do not measure how many instructions each query adds.

From `rollups/` the first command uses the standard library and the second
uses [the analysis dependencies](../requirements.txt). The full test
also verifies SHA-256 and extracts the counts from all original
[response bodies](responses.msgpack.gz), a gzip-compressed MessagePack
array ordered as in `profiles.json`. The returned self-profiles are
public aggregate query tables, not entire compiler traces.

```sh
python -S src/profile_results.py
PYTHONPATH=src python -m unittest discover -s tests -p test_profiles.py
```

Only if new service data are necessary, use a separate private cache.
Retrieval requires network access. It waits at least eleven seconds
between responses and new requests. The script stops on unexpected
errors. Add `--offline` to reparse an existing cache.

```sh
python src/profile_fetch.py ../cache-profile ../new.json --responses ../new.msgpack.gz
python -S src/profile_results.py --records ../new.json --output ../new-tables
```
