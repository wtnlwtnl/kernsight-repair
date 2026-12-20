# Can a single upstream change support two different repairs?

## Choice before separate builds

This follow-up uses the only project represented twice among the
four [CppPerf reproduction targets](cppperf-replay.md), snmalloc.
In one of those two cases the highlighted CTest target prints
durations by input size. A single
[upstream change](https://github.com/microsoft/snmalloc/commit/c73846e41808fa73552f12331a02b6b146a960fa)
edits just one source file. It changes both short copies and
architecture-specific handling for long copies. The archive comes
from [Ho et al.](https://doi.org/10.1145/3832783.3834606).
The two variants in their study and both CTest preflight runs
are known. In our preflight the parent and child spent about
6.40 and 3.17 s respectively on perf-memcpy-check. We have
read the code, including the printed labels and call sites.
We have neither built the intermediate versions nor inspected
per-size timings. This purposive experiment stays separate from
the four original suite comparisons.

## Intervention, oracle and scope

Start at parent c27dd10c. Use two edits S and L, both and only
the alternatives provided below. Time the actual parent and child
as end points. For each intermediate version start with the
child's template structure on GCC x86-64 with its 16-byte
register choice. Preserve the shared zero-size and bounds logic.

* S uses the child's short path through 16 bytes, with no
  architecture hook for larger sizes. The fallback copies blocks
  of 16 bytes, as in the parent.
* L uses the parent's path for sizes below 16 bytes and its
  ordinary 16-byte block case at 16. It uses the child's large
  copy hook from 512 bytes on.
* The two versions share the refactoring of helpers. A measured
  effect includes compilation and code layout differences in
  the resulting executable. We are reducing an available
  optimization, without inferring that the parent was a reported
  regression or that an unobserved maintainer wanted a partial fix.

Compare all four compiled versions to a byte oracle on valid
nonoverlapping copies using the supplied checked and benchmark
entry points, including lengths 0 through 1024, all larger
benchmark sizes and near powers of two through 131072. Check
output bytes, untouched surrounding bytes and return values.
Also run the unmodified project func-memcpy-check target on all
four versions for each compiler setting. A failed check vetoes
the version. Require both endpoints to pass. Keep failures.
Use disposable offline builds, no system installation, one CPU
per invocation and bounded time. Record all source, compiler,
binary and command identities. A preflight may settle build and
parser issues. Do not tune the design on observed clocks.

## What is measured

The primary target is the unaltered upstream perf-memcpy-check
benchmark in the archive's Debug configuration with -g0 as in
the CTest preflight. Use one invocation per request. It emits
10 readings of 1,000 copies at each of 178 sizes, traversed
in the same order. The **second timing column** calls the
library implementation under study, via memcpy_unchecked.
Despite its name, the first column calls memcpy_platform_checked,
which performs a check then calls the platform implementation.
The last column is a platform comparison. Do not take the file
name or CSV labels as evidence that the first column measures
the changed implementation.

Sum the second column in each of the three consecutive phases
0–16, 17–511 and 512 bytes and up, defined by the implementation
before measurement. Require all sizes, order, multiplicities and
nonnegative readings, with positive totals. The job is all three
phases of this operation. Also keep the other two columns and the
elapsed process time. Compare against the elapsed-time goal too,
which includes setup, the other implementations and output.
These phases are constructed obligations on a real measurement
loop. They are not CI limits requested by this project.

Repeat under three declared changes, keeping results separate.
In a second driver replace only the second call with the existing
memcpy_checked wrapper. Run both drivers also with -O2 added,
retaining the same runtime checks and warnings. This gives four
conditions on one change. No extra repetitions by outcome.

## Frozen schedule

Use seed 7384642 for condition order, phase permutations and
the number m of unchanged pairs per condition drawn uniformly
from 4 through 12. Use a fresh independent OS bit for the
slot of every live monitor invocation and for the orientation
of every confirmation block. Start a journal entry before
each block. Do not replace measurements after a failed launch.

1. Run 16 references using the full upstream optimization SL.
   Follow with all 24 matched pairs. Before the controlled
   change both slots are SL. Thereafter the live slot becomes
   the parent. Set the three limits to 1.5 times the per-phase
   reference medians. Require more than 20% saving and the sum
   limit throughout. Use the [serial alarm](serial.md), counting
   its first signal only. For comparison compute two live highs
   and the [immediate rule](immediate.md) without transferring
   pilots to a different stop. Early alarms consume the opportunity.
2. Rank the two edits by the smaller projected contribution
   to recovery over the last two live measurements at the alarm.
   Link S to the short phase and L to the long phase. Break ties
   by source order. Pilot every version on each of three new
   requests in random order. Freeze one rule by the ordinary pilot.
   If feasible, apply serial confirmation on 52 executions with
   a fresh permutation of non-control arms and a random reversal
   per block. Check the opposite-order assertion separately.
   No alarm, no timely alarm, a failed proposal, an invalid run or
   a failed confirmation cannot yield a supported report.
3. Collect a diagnostic pilot even after silence, using source
   order for ranking then. Collect another 20 blocks in both
   orders on **all four versions** for each completed condition,
   regardless of nomination. In each block shuffle the three
   alternatives, run the parent first and last with the remaining
   order reversed, adjacent, and randomize which sequence runs first.
   The large panel can affect timings. It allows direct assessment
   of all choices even if the procedure did not choose a pair.
4. Require at least 11 of 20 hits and at least 11 valid misses for
   every proper nonempty subset separately per assessment order.
   Enumerate all eight deadline choices. Compare the frozen rule,
   a fixed action and a switch on one deadline on the same evidence,
   recording when a comparison lacks the required timings. As a
   separate diagnostic, count feasible minimal actions on the later
   panels with no condition on selection. Inspect how often requiring
   either or both extreme phases changes these actions, the rank of
   the larger median saving, and the parent and full versions' elapsed
   times. The diagnostic cannot issue decisions. Attribute no
   independent defects to sizes, repeated copies or compiler settings.

Report per-condition denominators, valid launches and costs.
The serial statement concerns observed histories within one
specified run. There is no family-wide significance claim across
the four conditions or extrapolation to production traffic.

## Build record

The first build at dd8413b compiled all 32 executables. Its shared
launcher tried to mount a temporary Testing directory after making
the build tree read-only. All 16 check processes exited with the
same launcher error, before executing any project code. We verified
the four parent programs separately with the directory present.
Both timing parsers confirmed 1,780 complete data lines and the exact
CSV digest. No size-specific durations entered the design. The
[initial checks](../results/copy-phases/preliminary.json) are separate
from formal observations. The corrected builder creates the directory
before mounting and uses fresh builds and fresh checks. It uses the
flags in the upstream CMake build directly, without CTest discovery.
The functional executable and both drivers are compiled separately.
The label "check" in the original executable is preserved through
its compile definitions.

In the formal stream the implementation mask is 0 for the parent,
1 for S, 4 for L and 5 for SL, matching the short and long stage
positions. The eight requirement masks independently protect stages
1, 2 and 4, with 2 denoting the middle stage. For the independent
rank diagnostic, compare medians of within-block relative savings
for S and L on each later order. A tie remains a tie. Use 1.5 times
the median full launch elapsed time from the same 16 references
for the supplementary process-clock check. It includes the namespace
launcher. The main decision uses the internal clocks exclusively.

### Fresh runs

Use a disposable x86-64 Linux environment with GCC, bubblewrap,
unprivileged user namespaces, the Python project environment and
one available CPU. The sample selects CPU 0. During preparation
the two archives are fetched and checked against
[the upstream hashes](../manifests/cppperf.json). All C++ build
and run commands are offline, including the extra test on
1,105 lengths. Retain the output directory between steps.

~~~sh
taskset -c 0 python scripts/sandbox_series.py scripts/copy_build.py --fetch
taskset -c 0 python scripts/sandbox_series.py scripts/copy_trial.py
python scripts/copy_study.py
~~~

The adapter checks the source and binary bindings before launch.
The [original MIT notice](../results/copy-phases/LICENSE) covers the
upstream snippets used to splice the two paths. The measurement
scripts in this repository are separate.
