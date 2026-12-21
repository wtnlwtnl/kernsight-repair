# Why one historical configuration needs its own run

21 December 2026 UTC, after [the plan](PLAN.md), before any observation
in this extension. The November suite used in the CI repetition lacks the
exact benchmark `serde-1.0.219-threads4`. In the archive this name is
paired with `frontend_threads=1`. The latest rustc-perf commit found
before the version time of #161208 (17 August 05:47:43 UTC) has an
[explicit `-Zthreads=4` in this benchmark's own configuration](https://github.com/rust-lang/rustc-perf/blob/e2e8e73dc65fc806e01e9aecba6dff19442b6832/collector/compile-benchmarks/serde-1.0.219-threads4/perf-config.json).
The dimension alone cannot tell us the effective historical invocation.

Do not substitute the ordinary serde workload. Mark #161208 as outside
the common snapshot and single-thread environment. As a separate
diagnostic, take the exact benchmark at revision
`e2e8e73dc65fc806e01e9aecba6dff19442b6832`, including its lockfile and its
four-worker option. Pin the instrumented processes to one CPU as before.
Use a dedicated copy of the capture shim with no additional thread
override. Require exactly one thread option and verify it in every
captured invocation. Keep the same versions, keys, scenario setup,
repeat count, controls, margins and range checks. The exercise does
not establish which thread count the service actually used. Treat
the other events as a distinct uniform setup.

The main panel uses the full key including the benchmark name. Its
matches do not equate this variant to a run of ordinary serde. Check
the number of flagged events, complete panels and additional matches
that depend on this specific name.
