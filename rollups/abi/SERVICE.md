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
