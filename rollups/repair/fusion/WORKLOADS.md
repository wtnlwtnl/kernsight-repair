# Does a real workload use the changed walk?

Exploratory check, 22 December 2026 UTC. The first compiler in
[the diagnostic exercise](PLAN.md) is built, a few of its diagnostic
numbers have appeared and the W version is building. We have not
profiled Fuse on the 58 benchmark configurations. We know the commands
of the earlier 31 and the A-only selection of the additional 27.
We specified a subgroup from the requested output type. The request
cannot tell us which symbol lists were actually computed.

Keep both existing panels intact. Run the **untimed checked compiler**
on all 58 workload configurations as a separate step. Reuse the same
Cargo capture, compiler arguments, input trees and preparation of
incremental states. Record the checked compiler, the command, the
exit status and the walk counters on the final invocation only.
Verify that the benchmark, flags and scenario agree with the invocation
of Fuse. Never profile the compiler containing the assertions.

1. Retain the original prediction based on binary output requested in
   the command. Tabulate that prediction against positive shared-name
   counts. Keep cases with no call, a call but no reuse, and positive
   reuse separate. Coverage is the number of tasks exercising the
   assertions and the number of ordered lists compared. A skipped
   collector supplies no evidence of equality.
2. For each configuration compare both complete lists in order, including
   aliases and names. Report any failed process separately. In successful
   cases with both original walks check that the fused walk makes the
   larger of the two original visit counts. A symbol that would have
   appeared in both lists should reuse the export entry.
3. Align the outcomes by cell with the original instruction counts.
   Compare the number of savings and increases of at least 0.2% of
   Joint between configurations with and without observed reuse, showing
   the two workload panels separately. Keep the data needed to check
   other magnitudes and extrema. Include counterexamples. This is
   descriptive, since many configurations may share the same cause.

The instrumented compiler can differ in optimization and order of
evaluation. Positive counts on this compiler only support a mechanism.
No timing outcome is used to select configurations or assert equality.
