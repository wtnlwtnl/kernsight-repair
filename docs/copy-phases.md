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
