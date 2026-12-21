# Are the proposed edits useful for flags on the original workload suite?

21 December 2026 UTC. Exploratory step after inspecting the original
service comparisons, the 24 source variants, results for Whole, Removed
and Inline, and partial measurements on Ordered. We have read benchmark
names, costs and matches for the 158 targets, including the effect of
several candidate resource cutoffs on the work list. Some of these cases
were used for choosing the earlier probes, and some have already been run
on official binaries. No Peek, Both or Joint measurements are available
at this point. This is a test of transfer to additional workloads within
one event. It cannot provide a new independent event.

## Population and fixed sample

* Start with **all** archived rising x86-64 instruction flags for #165760
  (158). Set a cost limit of one billion archived parent instructions
  per configuration. This retains 58. It deliberately favors cheap keys.
* Keep all 16 below that limit where the match set differs from the
  singleton {#165458}. These include cases with several matches and
  cases with none. Among the 42 with only #165458 take one per benchmark
  name by smallest parent count and then cell ID. This gives 15 more.
* Publish the entire selection table with reasons. All three configurations
  matched by D are in scope. Retain each of the 31 keys selected even if
  build or trace capture fails. No substitution or treatment as a nonmatch.
  Report the four groups separately. These 31 keys are unrelated to the
  31-event repetition design, although a configuration can occur in both.

## Intervention and references

Use the frozen source hashes from the [factorial](../../factorial/README.md)
and [repair](../PEEK.md) exercises. P is the true parent, W is the whole
merge, R is R-111 with just the later replacement. Both adds Peek to R.
Joint adds [Split](../liveness/PLAN.md) to Both. The last two retain B,
C and D. Prefer the same immutable snapshots as the repair runs when
available. Rebuild P, W and R with the original options. Record hashes
and check whether any compiler differs from the earlier run. Require a
common Cargo and LLVM version. For a fresh run all five can be rebuilt.
A cost saving due to an edit elsewhere does not establish the original
mechanism.

Use the pinned rustc-perf archive, lock files, one front-end thread, and
both [version controls](../../replication/DETERMINISM.md). Capture the
compiler leaf from Cargo. Prepare fresh incremental state, with the
intervening unchanged step for a patched scenario. Use three instrumented
processes per key and binary. Shuffle keys by a fixed seed within each
build, keep version and CPU records, and do not use wall time as the
metric. Compilation, CI binaries and measurement differ from the service.
Confirm identical effective leaf options across versions for each key.

## Report failures before claiming success

Compare W, R, Both and Joint with P. Primary summaries are the numbers
of selected keys within 0.2% of P on the median, adverse changes over
0.2% compared with W, and whether **every** selected key meets that
parent limit simultaneously. Count the subset for which W actually
misses that local limit and how many are recovered. Show individual costs,
all original limits of 0.1, 0.2, 0.5 and 1%, and a check with the least
favorable of the three observations on each side. Separately compare
R to W, Both to R and Joint to Both, particularly on D's html5ever
and B's issue-58319 and unused-warnings. These local limits are decision
examples. Do not reinterpret them as service flags. Retain all adverse
changes on the selected keys, including where additional matched
configurations do not improve. Retain the earlier input and functional
checks separately. A successful local probe does not establish that an
implementation is ready to submit upstream.
