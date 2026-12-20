# Do the archived C++ test delays recur on a new host?

## Selection before builds

This study follows the [CppPerf masking audit](cppperf.md). We have
seen all published results and our own comparisons on those data.
Among all 347 commits take all four backouts which (a) pass the
combined 5 ms and missing-reading check and (b) use one CTest command
on each version. The second restriction is a response to a clock
discrepancy in the other group. We have inspected the metadata, CMake
settings and some source changes and downloaded the snapshots.
We have not built, run or timed either version of any of these
projects locally. The strongest single test under the combined
perturbation is fixed. Use the lexicographically first in a tie.

|Repository|Optimization|Earlier revision|Test|Conservative published-data lower bound|
|---|---|---|---|---:|
|kimwalisch/primecount|5752c0bc|34b9c89a|api|29/30|
|microsoft/snmalloc|a3660c40|db3580a9|func-memory-16|29/30|
|microsoft/snmalloc|c73846e4|c27dd10c|perf-memcpy-check|29/30|
|google/highway|1fe1df05|404c3c81|ThreadPoolTest.TestPool|8/15|

No inference of causation from the previous times. In Highway
part of the source change targets ARM instructions. We use x86-64.
In primecount the same change of cache limit appears in two files.
The two snmalloc commits share a project and related code.
None is an observed backout. Retain all four in the denominator
including any that cannot be built or run.

## Fixed comparison

1. Use the [two exact revisions per case](../manifests/cppperf.json).
   Compile in a disposable, offline workspace with GCC, CMake,
   Debug and the project test options from the publication metadata.
   Use one core for execution, with OpenMP explicitly limited to
   one thread. Do not disable tests. The internal project may create
   its own threads. Make only documented build accommodations shared
   by both versions, such as dependencies, warning settings, or reduced
   debug symbols. Keep optimization settings unchanged. Never execute
   command strings from the publication. Run the projects' CTest
   targets with a time cap of 360 seconds per suite. Save evidence
   for each failed attempt. Allow one or more readiness runs to settle
   compatibility and check the identity of the test. None of those
   measurements counts as trial data. Freeze the working build,
   list of tests, time extraction and identities before the trial.
2. Match the named test and reported suite on **the same invocation**.
   Use CTest's real total and its individual test durations. If the
   published name is an inner test, use its printed time inside the
   full suite. Save the invocation elapsed time too. All tests must
   pass and selected tests must be present exactly once. Preserve
   the same executed test set on both versions. Log omissions and
   invalidate the trial on any unexplained difference. Do not silently
   substitute a different test, a subset, or a simulated success.
3. Use 16 fresh optimized-version runs to fix the two median
   references. Then run 13 new matched blocks, one launch per
   version per block. Use a fresh fair bit from the operating system
   for every block's order. Hold all builds and clock choices fixed.
   Count blocks in which the earlier revision fits the whole-suite
   budget at 1.5 times reference and exceeds the chosen test limit
   at 1.5 times reference. The stricter count also requires that
   the optimized version fail to save strictly over 20% of total
   time. Report every count and the number of cases with at least
   7 of 13 blocks. Compare the optimized version itself to the same
   budgets on these 13 blocks. Compare single-sample medians and
   the masked fractions in both execution orders descriptively.
   For the two backout criteria also show a more conservative count
   by moving clocks adversely by 5 ms as in the original study.
4. This is a transfer check on selected witnesses at one operating
   point. It does not increase the number of CppPerf patches and
   cannot estimate the prevalence of masking. The majority count is
   descriptive and has no false-claim guarantee. In particular it
   cannot be substituted for a confirmation, or combined with the
   archived timing vectors as if they were new measurements from the
   same distribution. Later tests on a reduced collection, another
   workload or a different build are separate.
