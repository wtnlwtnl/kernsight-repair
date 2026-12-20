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

The test-only module in the historical tree also omits a
prototype. GCC 14 rejected the implicit declaration of
`sqlite3ErrStr` at its single use, line 315. A syntax-only
check with its declaration from the same revision of
`src/sqliteInt.h` compiled. For the supplementary run,
compile a two-line wrapper in the fixture target. Require
that the exact declaration still appears in that header.

~~~c
const char *sqlite3ErrStr(int);
#include "src/test_superlock.c"
~~~

This is an additional build accommodation after the failed link,
not part of the initial experiment. No diagnostic is suppressed.
The historical files, TCL inputs and amalgamation hashes must
stay unchanged.


[All three builds](../results/dbregress/fts3-fixture.json)
completed with identical engine digests to their respective
timing builds. None finished the test harness successfully.
The installed version supplies no passing comparator. This is
still missing evidence. The original table retains the three
failed builds. Rebuild the separate check with
`python scripts/dbregress_fixture.py` after the initial Tcl tests
or verify the records with
`python scripts/dbregress_fixture.py --out results/dbregress --verify`.

## Outcomes on all twelve cases

We matched each Candidate to the parent in its Fossil manifest.
There were 36 historical builds and 36 attempted intervention
builds, including trials of finer partitions. Check [build.json](../results/dbregress/build.json)
for the diagnostics. Of 72 targets, 62 compiled. Eight cases
started with multiple units. Only three supported more than one
independently switchable group. We saw no mismatched result
checksums or counts on the two original workloads in 5,536
driver launches. A repeated result on those inputs can still
hide a semantic change.

In the [timing log](../results/dbregress/study.json), 10 first alarms
occurred after the switch and two streams were silent. The unchanged
scalar-subquery control signaled at index 28. Of nine nominations,
five passed confirmation and all five had assessment support.
All were singleton actions, identical for all four sets of local
limits. This set provides **no advantage for conditional rules**.
Three supported actions were partial by source units (3/3 among
multi-group cases, 3/12 overall).

The **Check** column shows votes against the required confirmation
cutoff. Assessment counts use 20 subsequent requests. All vote
columns apply both local limits. Parent, full reversal and Fixed
are measured comparisons with the same installed version. These
columns include the actions of unselected or silent cases. The
first observation after the transition is number one in the Alarm
column. Dashes indicate absent alarms or absent proposals.

|Case|Units / groups|Alarm|Proposed group|Check|Held|Parent|Full|Fixed|
|---|---:|---:|---:|---:|---:|---:|---:|---:|
|Join order|12 / 2|2|2|**13 ≥ 12**|17|16|14|15|
|ORDER BY LIMIT|5 / 1|2|1|**24 ≥ 18**|19|18|19|20|
|View coroutine|3 / 1|–|–|–|–|6|5|5|
|JSON snippet|4 / 1|–|–|–|–|5|6|5|
|Covering index|7 / 1|3|1|10 < 18|7|12|7|4|
|FTS3|1 / 1|2|–|–|–|8|7|7|
|Scalar subquery|1 / 1|1|1|16 < 18|19|12|19|17|
|File size hint|1 / 1|2|1|12 < 18|1|0|1|1|
|MIN/MAX|2 / 2|2|1|**15 ≥ 12**|19|18|17|19|
|Pushdown|5 / 1|2|1|13 < 18|11|14|11|9|
|LEFT JOIN|1 / 1|2|1|**21 ≥ 18**|19|19|19|17|
|In-memory insert|3 / 3|4|1|**25 ≥ 18**|14|14|17|19|

The scalar-subquery and pushdown proposals crossed the majority
on assessment after falling short in confirmation. Neither becomes
an issued repair. Both also have adverse or incomplete functional
evidence. A large primary-workload speed ratio can coexist with
little change on the negative control or a poor showing against
the absolute limits. The next table takes medians **after**
dividing Candidate time by alternative time in each matched
request. A value above one favors the alternative.

|Case|Proposed primary|Proposed control|Fixed primary|Fixed control|
|---|---:|---:|---:|---:|
|Join order|2,118.13|1.07|2,230.70|0.96|
|ORDER BY LIMIT|731.96|1.02|730.64|1.04|
|View coroutine|–|–|1.12|0.98|
|JSON snippet|–|–|1.13|1.17|
|Covering index|1.28|0.97|1.12|0.98|
|FTS3|–|–|2.16|1.01|
|Scalar subquery|304.35|1.00|277.48|1.07|
|File size hint|11.47|1.07|8.12|1.09|
|MIN/MAX|2,105.60|1.02|2,233.16|1.07|
|Pushdown|719.88|1.03|739.22|1.03|
|LEFT JOIN|600.55|1.00|628.81|1.04|
|In-memory insert|1.71|0.97|1.77|1.11|

### Source scope and behavior

A line count exaggerates the evidence for partial rollback.
Run the C preprocessor in preprocessed-input mode with comments
and line markers removed and definitions retained. The three
partial interventions give [two code differences](../results/dbregress/scope.json).
The in-memory proposal keeps only comment edits in pcache.c and
pcache.h. Undoing the pcache.h change in addition to pager.c
produces the same executable. The full reversal has a different
binary digest, so the source check implies no binary identity.
Join order restores the latter six of twelve diff groups in where.c.
MIN/MAX restores select.c while leaving where.c.

Combine [independent query answers](sql-behavior.md) with the
changed test files in [decisions.json](../results/dbregress/decisions.json).
MIN/MAX and LEFT JOIN introduce incorrect results. Join order
retains existing differences and changes test coverage. In-memory
insert passes its 16 checks but has no changed upstream test file.
Only ORDER BY LIMIT passed both checks. It restores all selected
engine changes. Thus **zero** proposals have both kinds of support
and keep a non-comment engine change. We cannot infer safety of
a source reversal from a timer, even after confirming both local
limits on an independent assessment batch.

### Reproduce the additional checks

Run after the setup, timing and changed-test steps above.

~~~sh
python scripts/dbregress_scope.py
python scripts/dbregress_behavior.py
python scripts/dbregress_examples.py
python scripts/dbregress_decisions.py
python scripts/scale_study.py --root runs --panel dbregress
python scripts/scale_study.py --root runs --panel dbregress --parts
~~~

The [scale replay](scale.md) treats the alarm, minimum saving and
absolute limits separately. See [the run ledger](../results/extra-cpu.jsonl)
for elapsed times and the initial failed source audit. The build,
timing sweep and first full Tcl run took 2,910, 2,826 and 1,900
seconds respectively on the shared machine. Process resource
counters can omit sandboxed descendants.

## Relation to the associated preprint

After completing our runs and source checks we located the
[November 2026 manuscript](https://arxiv.org/abs/2611.36905v1)
by Sun and Kan. In Sections 5.1 and 5.2 their acceptance screen
uses a primary trigger, a negative control, a 5% criterion and
a fixing revision. It retains 31 of 55 measured families. Their
evaluation covers 22 of the 31, including 12 SQLite cases. They
also ask whether the boundary at the later fix explains a
detector's timing alert, using the change across the fix and
its first parent. They report reaching seven families with
the detector configurations, over all four database systems.

Our intervention trial receives both workloads. It tests a different
hypothesis after the trigger is known. It compares edited programs
with the installed revision and checks the behavior of the proposed
edits. Ten timely alarms in twelve SQLite streams cannot be compared
as a detection rate with their seven of twenty-two. Their fixing
boundary and a comparison against our later-revision run are also
different experiments. The cited version is a preprint. Our input
provenance remains the October archive linked above.
