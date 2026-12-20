# Can part of a real introducing commit be undone?

## Cases fixed before trial builds and local timings

An unedited upstream test suite and a controlled mixture of historical
optimizations answer different questions. Here the slow change itself
comes from a third-party study, not a mixture assembled for this work.
Use [DBRegress, 29 October 2026](https://doi.org/10.5281/zenodo.23765623)
and its 22-case audit. This is an archive reference. We have not
established a peer-reviewed publication for the associated manuscript.
The authors selected 22 executable cases from 668 public families
through screening, mechanism quotas and successful reference
measurements. Independent review was still pending in the audit.

Take **all 12 SQLite cases** in that roster. The other two engines
use different protocols and build systems. SQLite supports a private
process per measurement on one CPU. These 12, including a transaction
sequence and a file operation, form the denominator throughout.
We know their selection, workload definitions, approximate scales,
reference version relationships and drivers. We have looked at the
number of file and hunk changes on GitHub and have started retrieving
the source archives. Their regression status is known. We have not
built a local variant or measured a local outcome.

Use the three commits specified for each case. Base and Candidate
are the reported parent and its immediate child. Fixed is a subsequent
upstream repair revision and may contain other changes. Compare it
separately. The method can access the Candidate and Base code and
the reported workloads. It cannot read the Fixed code, timing outcomes
or diagnosis. This is an intervention experiment on an already known
version interval. It cannot measure discovery of relevant inputs.

## Construct an intervention space without using timing

* Retain the Candidate tree. Find modified engine files in `src/`
  or `ext/fts3/` with suffix .c, .h or .y, omitting test*.c.
  Restore from Base. Record all changed paths and sizes, including
  out-of-scope ones. Never substitute Fixed. Make a deterministic
  list in path order. If only one file changes, partition into the
  edit groups of a three-context-line diff (Python SequenceMatcher,
  autojunk disabled). Keep all operations in such a group together.
  More than one file gives whole-file units. Retain just one if
  there is one. Reversing all units must restore every selected file
  byte for byte. Do not split one line. Record file additions or
  deletions as indivisible units.
* Partition the ordered units into at most three contiguous groups.
  Try the largest number first, using the earliest groups for
  remainders when the sizes differ. Require that every combination
  builds. On a compilation failure retain its diagnostic and reduce
  the number of groups by one. Do not choose group boundaries by
  timing, outputs, authors' fixes or alternative compiler settings.
  If there is no usable partition count no return. A single block
  is a real rollback but cannot show reduction within the change.
* Use the historical make target for the amalgamation, one fixed
  GCC toolchain, -O2 and -DNDEBUG. Enable FTS3 where requested.
  Build and run in disposable Linux sandboxes with no network.
  Record compatibility issues before measurements. Use the four
  published benchmark drivers with the supplied SQL and repetitions.
  Respect which driver and flags belong to each case. Do not patch
  driver or workload after seeing treatment times.

## Measurements

A request consists of the published primary workload and its negative
control, on separate fresh databases, in random order. Measure the
sum of their internal durations, excluding setup exactly as in the
drivers. The pair of workloads is our constructed analysis unit.
They are not an observed end-to-end application request. Keep
durations, row counts and result digests separately. For the native
case use an empty, private file in the process's temporary directory.
Keep the output checks on the original number of operations. Use the
reference timeout per process. Preflight on Base and Candidate,
then every alternative, checking published row counts and digests
where given and identical results on both workloads relative to
Candidate. Never impute a duration at a timeout. A failed alternative
supplies neither hits nor misses. A failure on Base or Candidate
prevents a recommendation. Benchmark agreement is a weak check
on other uses of the library.

1. Randomize case order, primary/control order per request (common
   across versions), and version order within each block using
   separate streams of seed 51266822. Use 23 Base requests followed
   by 12 Candidate requests for monitoring. Also measure an unchanged
   Base stream sharing the first 23. Select using the first two-high
   alarm on the total or either channel, with 16 warm references.
   No credit for an early or absent first alarm. Record the channel
   at the trigger. Rank the tiny list of source groups in file and
   position order. Use measured interventions to distinguish them.
   Attribute no success to locating a commit among several versions.
2. Use the [three-edit extension](wide.md) at an 80-execution cap
   with a three-request pilot, in size then position order.
   For a singleton in a one-group study use 18/26. For two groups
   require 12/16 for both sizes. For three groups use 18/26, 10/13
   or 5/5 by nominated size. Keep the 20% strict saving, 1.5
   multipliers and ordinary output veto. Test the same frozen
   proposal without flexible labels as a comparator. Record the
   candidate's full source reversal, actual Base and Fixed as
   separate comparisons at assessment. Count only nominal goals.
3. Collect a dense blocked design of three pilot, 26 confirmation
   and 20 new assessment requests, even for a missing alarm.
   Use the required prefixes only. Include Base and Fixed in
   assessment for comparison. A supported condition requires over
   half the assessment votes. The primary outcomes are supported
   all-stage returns among **12**, and the number restoring a
   strict nonempty subset of the selected engine changes. Also
   report supported complete rules, the full roster, build and
   behavioral attrition, sizes, alarms, median ratios on both
   workloads, and behavior of unmodified Fixed. Report the
   partial-reversal count separately for cases with a buildable
   multi-group partition. If measured, the full action counts
   even for a one-group case in diagnostics only. No tuning or
   retesting a different proposal after a rejection.
4. Keep timing-based and test-based conclusions distinct. Inventory
   changed upstream Tcl tests between Base and Candidate. Where
   feasible run them separately, comparing to Candidate. Record
   compilation and harness failures explicitly. A newly failing
   test is a veto on deployment regardless of timings. A missing
   or unrun test never counts as a preserved pass.

The released archive makes successful reproductions likelier by
construction. Repeated drivers reuse a single task per case. Do
not count them as independent regressions, use binomial error
claims for hardware runs, extrapolate to earlier regressions that
did not survive data selection, or recommend reverting an SQLite
source change on the basis of two microbenchmarks.

## Source inspection and compatibility notes

The [archived inventory](../results/dbregress/sources.json) checks
all 36 commit snapshots and compares the first parent in each
Fossil manifest with the published Base. All 12 agree. Four sources
have just one unit and eight have more than one before trying
compilation. The introducing commits date from 2010 to 2023.
Eight changed one or more Tcl test files still present in Candidate.
All changes and fixture digests refer to the audit record, even where
earlier reference packages remain elsewhere in the original archive.

We checked amalgamation generation only on the candidate versions
of the JSON, size-hint and join-order cases. An initial sandbox on
the JSON case lacked the target of the system awk link. The sandbox
now maps the awk and cc link targets to the installed tools. All
three generated the amalgamation. No timings or database queries
were involved. The Tcl development package is unpacked locally.
A nominated full action counts as an all-stage return if it passes
both phases. An unselected full action is diagnostic only and no
full action counts as a strict partial reversal.

~~~sh
python scripts/dbregress_data.py --fetch
python scripts/dbregress_build.py --fetch
~~~

The initial inventory can also be checked against the archive with
`python scripts/dbregress_data.py --out results/dbregress --verify`.
Use Debian 13 on x86-64 with GCC, make, Tcl 8.6 and bubblewrap.
The build downloads the specified development headers into the
data folder without installing system packages.

## Before launching the drivers

The [runtime](../scripts/dbregress_trial.py) records a cold launch of
each supplied driver at preflight. These calls are separate from
monitoring and decision counts. Every driver includes the archive's
own setup and measurement loop. For count-only manifests, also compare
the returned digest with Candidate, separately for each workload.
The published SQL drivers compute a checksum over the measured output.
For the JSON insert the measured SELECT returns just a count.
Correctness on the inserted names is unobserved.

A failed preflight bars that arm, and a process error or timeout
ends further launches of the same binary in that case. Mark all
skipped slots. A failed installation preflight precludes the case.
Each completed measurement must reproduce the Candidate preflight
output. Use the same pair of references at the monitor, the pilot,
confirmation and the held assessment. An ineligible control or
installation cannot support a decision. Keep agreement of the
changed Tcl tests as a separate check. None of these checks proves
that arbitrary API clients will work.

~~~sh
taskset -c 0 python scripts/dbregress_trial.py
python scripts/dbregress_study.py
python -m pytest tests/test_component_rules.py tests/test_dbregress_data.py tests/test_dbregress_trial.py
~~~

Use an available logical CPU. A fresh `runs/dbregress-bin` requires
the previous build step even if results are available elsewhere.
After a process interruption `--resume` checks the environment,
binary and program fingerprints and every completed launch in the
journal. Reuse this option only for the same schedule and data.

## Checking the changed tests

The [test runner](../scripts/dbregress_tests.py) uses the Candidate
copy of each changed Tcl script even on Base and Fixed. Use that
version's testfixture binary and support files. Build on the same
source groups and with the same configuration command, on a fresh
tree, and run each file in a fresh private directory. SQLite's
test binary can turn on features omitted from the timed driver.
Keep test outcomes separate from measured performance.

Count a preserved file only if Candidate and its counterpart both
finish with zero errors, at least one explicit named pass and the
same named passes in the same order, with matching final counts.
The harness count may include an accounting check. The separate
named count excludes that check. A pass on Candidate followed by
a reported test failure is a veto. A compiler diagnostic, an empty
file, a changed list of passes and a timed-out script (240 s)
are separate inconclusive outcomes. A test script that cannot
be validated against Candidate earns no credit. Keep all outcomes
including for unselected versions and every changed test.

~~~sh
taskset -c 2 python scripts/dbregress_tests.py
python scripts/dbregress_tests.py --out results/dbregress --verify
~~~


### Historical build lists

The [initial fixture probe](../results/dbregress/fixture-probe-original.json)
keeps the linker error and success fingerprints from the first
three candidate checks. In the 2010 join-order snapshot the test
main calls Sqlitetest_demovfs_Init. The repository's main.mk
includes src/test_demovfs.c but the Unix Makefile.in omits it on
Base and Candidate. The Fixed version already lists it. On just
this case, and only when the template has the recorded digest and
the call, file and second build list are all present, insert the
existing test module into TESTSRC in the generated fixture Makefile.
The timing builds have already finished. This changes none of
their inputs, core source files, test assertions or interventions.


## Check of the test infrastructure after the run

The [original run](../results/dbregress/tests.json) compiled
31/34 fixture targets and executed 55 files including controls.
Candidate passed 11 of the 12 changed files. Three FTS3 fixture
targets (Base, Candidate and the reversal) could not link. The
linker did not find SqliteSuperlock_Init. On both sides of this
2010 commit, main.mk lists src/test_superlock.c and tclsqlite.c
calls that initializer, but Makefile.in does not list the file.
The later Fixed revision already includes it and ran the test.
The same type of mismatch arose in the earlier join-order probe
for another test-only module.

A supplementary check will rebuild just those three failed
targets using the identical command, with one addition of
the existing source to TESTSRC after configure. Require the exact
Makefile.in fingerprint, expected source list, initializer and the
same amalgamation digest as in the timing run. Keep unchanged
candidate tests, limits, invocation order within the file and
decision criteria. This does not reopen timing or the original
test run. FTS3 had no nomination.

On the join-order proposal all five changed files ran with zero
reported errors. The named passes of triggerA.test changed
from 304 to 258. The 46 omitted names are the final 23 serial
numbers of each of the transient and persistent parts of
triggerA-3. These names come from a variable-length allocation
test. This alone need not mean 46 fewer distinct source assertions.
We retain the predeclared coverage-change classification.
