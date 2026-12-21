# Repeating the compiler version controls

21 December 2026 UTC, after the unmodified local runner measured #162117
and #162907 and part of #163111, with dependency retrieval failures in
#162631 and #162859. No version-controlled repetition has run. The primary
[choice of tasks and comparisons](PLAN.md) stands. Keep all measurements
with the original runner.

Review of the pinned [rustc-perf wrapper](https://github.com/rust-lang/rustc-perf/blob/bdea34a4519f5e23bdcd651966219c3281ac534a/collector/src/bin/rustc-fake.rs#L20-L38)
shows two further environment variables used to reduce version-dependent
hashing noise. Repeat every selected task with both variables set to the
same fixed string as in the wrapper. Keep the actual compiler binaries
and their identity check unchanged. Set the variables during compilation
and incremental setup, including dependencies. Record the comparison on
the same archive hashes, suite, path within task, scenarios, instructions,
aggregation and event list as before. Use fresh target and incremental
directories for both conditions. Retain the same order of the four versions.

The controls are RUSTC_FORCE_INCR_COMP_ARTIFACT_HEADER and
RUSTC_FORCE_RUSTC_VERSION, both set to rustc-perf. This remains a local
measurement using a different host and instrumentation. Display paired
successes and disagreements for the three inequalities and report
incomplete records. Attribute any difference cautiously. The conditions
are run in sequence and timing and process placement may differ.
