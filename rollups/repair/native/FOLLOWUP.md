# Does sharing the scan change the duration of a complete command?

22 December 2026 UTC. We have seen the Joint instruction counts and
proposed [Fuse](../fusion/PLAN.md). Its first compiler has just built.
We have no Fuse profile results and have not run either timing panel.
Retain the [original panel](PLAN.md), including its permutation seed and
selection of commands. The following is a separate exploratory check.

* Use the same seven workloads, commands, order generation procedure
  and control of the installation path. In the second campaign replace
  the parent P by Fuse and change the ordering seed to `165760-native-02`.
  Keep Whole twice (w and x) and Joint (j). For each task run two
  warm-up blocks, then 96 complete four-way blocks. In each consecutive
  group of 24, use every ordering of the four roles exactly once.
* Primary pair within each block is Fuse versus Joint (fj). Also
  report Fuse versus Whole (fw), Joint versus Whole (jw) and the
  second copy of Whole versus the first (xw). Use the same failed-pair
  policy, descriptive summaries, elapsed and CPU clocks and four-group
  range as before. Show both Hello executables separately. A native
  time difference can include effects outside the instrumented command.
* A shared scan should matter more for the two programs that ask for
  linking than for the other five inputs. Report the measured signs
  alongside the same-binary control, including any contrary evidence.
  Do not match timings between campaigns. In particular we have
  no direct timing pair for Fuse and P. We will draw no conclusions
  about a small improvement simply from a point estimate. The
  instruction cap does not define a time requirement.

The two campaigns share compilers, tasks and hardware. Timing is a
secondary outcome. Neither campaign changes the instruction or behavior
tests, and neither can establish the performance of an upstream release.
