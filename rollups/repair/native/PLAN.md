# Do instruction changes recur as native timing changes?

Exploratory protocol, 21 December 2026 UTC. We have the source-grid
results and early observations on the parser edits (through part of
Both). We have seen some workload transfer counts and the absence of
additional matches with joint cycle flags in the archive. Joint has not
been built. No native timings in this design have been collected. This
check follows the distinction between instruction guidance and native
confirmation in [Si et al.](https://doi.org/10.1145/3828523.3857106).
It does not attempt to reproduce their application study.

## Versions and inputs

Use the same immutable stage-1 packages as the [workload
study](../transfer/PLAN.md) for P, Whole and Joint. Add a second
independently unpacked copy of Whole whose installed bytes must match.
Use fresh processes and the same absolute installation and working
paths for every role. Warm files by running each role twice per input
before recording a timed block. Exclude these warm-ups from estimates,
retain the observations and show how the two warm-up rounds compare
with the main measurements.

Use all five costs from the executable-output decision in #165760
(Hello debug, Hello optimized, unused, derive documentation and the
generated eight-segment path). Include path lengths one and four as
additional checks. Use the exact source hashes and the same compiler
arguments as in the instruction study. Run without instrumentation,
including the linker when requested. Check compiler status and the
presence of the expected outputs. Do not run the resulting programs.

## Schedule and outcomes

Use one CPU on the Linux guest. Start after the other major builds and
profiling runs, or with only an independent single-CPU job on a separate
logical CPU. Record the situation. Pin the driver and children to one
logical CPU. Host scheduling and frequency cannot be controlled.

Run **96 blocks** after warm-up. Each contains all seven tasks, in
shuffled order. Within each task in a block run each of the four roles
once. Use all 24 permutations of roles exactly once in each consecutive
group of 24 blocks per task, in a seeded random order. Clear outputs
and prepare a fresh directory outside the timed region of each run.
Preserve failed measurements. If interrupted, retain complete blocks
and repeat warm-up before resuming at the first incomplete block.

* Primary contrast per task is Joint against Whole. Also report Whole
  against P, Joint against P, and the second Whole against the first
  (A/A). These labels refer to fixed roles even when the second copy
  runs first.
* Record elapsed monotonic time across the command and CPU time charged
  to children (user plus system), separately. These include process
  launch or the child's work from startup and, as applicable, external
  linking costs. Instrumented counts for this paper generally cover
  only one process. Use the median within-block percentage change,
  relative to the right-hand version, with quartiles and the number of
  faster blocks. Report per-role time medians, not just ratios.
* Report the minimum and maximum of the four 24-block medians and
  whether they all have the same strict direction. Compare the effect
  to A/A variation in those groups. Do not turn the 0.2% instruction
  requirement into a time threshold. Avoid significance or equivalence
  claims, pooling tasks, dropping outliers, repeated testing until
  favorable, or treating repetitions as distinct software changes.
