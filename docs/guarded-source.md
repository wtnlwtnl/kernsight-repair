# Repair after an observed wrong answer

## Scope and disclosure before any build of the two guarded edits

This is a directed follow-up on the two [SQLite vetoes](sql-behavior.md).
We know the original triggers, timings, source changes, developers'
intent, tests, revision identifiers and small wrong answers. The
two new proposals are hand written using the introducing version.
The intervention code must never read the later Fixed source.
Keep the original failed proposals as failures. No extrapolation
to unknown issues, automatic synthesis, deployment or selection
from a population. These are obsolete versions in a private lab.

We study a narrower task than general SQL correctness. Given
a particular, reproducible lost behavior, can a local guard
retain it while recovering a benchmark? For each case, add
one alternative G. Do not tune the predicates based on new
timing or test outcomes.

* **MIN/MAX**. The new planner can accept order within an IN
  lookup. Breaking after the first ordered group with a valid
  row can miss a better value in a different group. In
  src/where.c restrict the older exit to a MIN/MAX with
  satisfied order, at least one level and **no** selected
  loop with WHERE_COLUMN_IN or WHERE_IN_ABLE. Otherwise
  use the unmodified new jump. The caller already has its
  query plan at this point. A and B are the original select.c
  and where.c restorations. AB restores both.
* **LEFT JOIN**. A column can come from an outer query and
  remain non-null after the view row has been null-extended.
  In src/select.c narrow the old TK_COLUMN exception to a
  direct rowid column of the substituted cursor itself.
  An ordinary expression or a column from another cursor
  still gets the explicit null check. The only rollback is A.

In both cases A has an archived answer counterexample. Treat it
as a deterministic exclusion from the admissible set. It cannot
establish a timing miss. Missing outputs, process errors, timeouts,
an existing discrepancy and absence of evidence do not establish
an exclusion. No closure assumption across supersets is valid.
The counterexample must be reproduced before a new claim.

## What must be checked

1. Build each G and the unmodified installation with the same
   toolchain. Require byte equality of the rebuilt original driver
   executable and engine amalgamation to their timing-study versions.
   Record the one-file diff, source and binary hashes. Reuse the
   original compiled reversals and parent for comparisons. Run
   testfixture on the Candidate tree with and without G, matching
   its engine amalgamation to the timing build. For MIN/MAX run
   every test/minmax*.test and test/where*.test. For LEFT JOIN
   run every test/join*.test and test/outerjoin*.test. Keep even
   tests with plan or operation-count assertions. Same criteria
   as the [initial suite](dbregress.md), with no rewriting of
   expected outputs. Report differences in coverage and distinguish
   result assertions from other failures.
2. Check the optimized binaries on the original two workloads,
   all 132 original probes per case, the small counterexample
   and a separate group of new targeted inputs. Publish the
   new input generator before querying those binaries. Record
   mismatches on the installed version separately from new
   ones. A repeat of an existing difference is no evidence of
   correctness. Analyze timing even when a test fails but
   report no validated repair in that case.
3. Use fresh tables for the timing test. Include a query similar
   to the reported regression and a second operation. For MIN/MAX
   make this second operation the optimization that the introducing
   commit sought to add. Measure whether the full rollback can
   recover the first operation while losing that benefit. For
   LEFT JOIN retain the direct join as negative control and
   distinguish it from the view. Use separate databases and random
   order within matched requests. Account for each query answer.
   Specify this design, exact hypotheses and sample counts in a
   second commit before making fresh timings. Do not choose new
   cases or conditions after seeing results.

The generic alarm, nomination and timing study is already
closed. This is a new, preselected contrast after localization.
It does not earn another opportunity within the original budget.

## Fixed query inputs

[Independent answer generators](../kernsight/sql_boundaries.py)
provide 320 integer MIN/MAX checks and 216 null-extension checks.
We cross-checked these expectations on SQLite 3.53.1 embedded
in the local Python runtime, before using either historical test
driver on them. All 536 checks agreed. The first panel crosses
five storage layouts, four collections of key/value pairs, eight
query forms and two aggregates. The other uses three tables, two
filters, nine expressions and four join conditions. Count rows,
count non-null projections and sum with a sentinel outside the
range of real values. This includes both local rowids and rowids
from the outer query. Do not treat a large number of queries
over a handful of templates as independent failures.

Run the 132 earlier checks, three small example probes, the two
published workloads and the directed panel on every binding of
each case, adding G to those already measured. The later Fixed
binary is a reference after freezing the guards. A total of
457 checks on seven bindings and 353 on five require 4,964
isolated executions. Compare the typed checksums and counts to
an independently generated ordered row sequence. The published
LEFT JOIN query has no explicit order. We check its observed
ascending primary-key sequence as a regression constraint, even
though SQL need not guarantee this order.

Record all Tcl script outcomes, also when the Candidate fails
a test or no counts are available. Compare each guard only to
its own unmodified, introducing revision. On the originally
changed join2.test use the full file. The new panel deliberately
broadens this coverage.


## Frozen timing challenge after the original experiments

At this point we have specified G and begun compilation. We know
the previous workloads, all of the historical timing and behavioral
outcomes, and the database sizes below. We have not launched G or
timed the new workloads on any historical build. Freeze a single
conjunction before inspecting the new results. Never silently
replace a failed contrast with another.

### Work

One request consists of two operations in separate processes,
each with its own setup. Exclude setup time, retaining the
original C driver's planning, execution and checksum cost. Use
a single assigned CPU. Match the data, order of operations and
repeat counts across versions within a request. Generate new
data from separate deterministic seeds for every confirmation
and assessment request. Shuffle version order within request.
The two operations are synthetic combinations. Their sum is
a policy choice, not an observed application trace.

* **MIN/MAX**. Operation Q is a join over 16,384 to 32,767
  events and four categories. Exclude two category names as
  in the reported regression. Vary the phase and direction
  of the assignment to categories. Operation P is a grouped
  IN lookup on a covering index (group, value), with 16 groups
  and four selected groups. Vary the selected keys and values.
  Choose MIN or MAX per request. Use 80 iterations for both
  operations. Require exact expected integers. The new operation
  specifically measures a benefit the change intended to add.
* **LEFT JOIN**. Q uses a rowid-primary-key view and P uses the
  underlying table with the same join predicate. Vary a sequence
  of 750 to 1,249 keys, including gaps and offsets, filtering
  out one residue class from the right side. Read the last five
  rows, in explicit left-key order, 30 times. The unfiltered
  original query in the earlier experiment lacked this order
  clause. Verify every returned integer and null.

### Decisions

Use the installed program C and its actual parent H as live
comparators on every request to account for workload size. This
differs from the original fixed reference. The job must save
**strictly** over 20% relative to C and consume at most 1.5
times H's total. Require Q within 1.5 times H's Q as well.
Call this the recovery goal. For the **retention** goal also
require P within 1.5 times C's P. These local budgets intentionally
use different revisions. An edit can meet the first goal yet
erase a benefit. Do not use the sum of these two local limits
as the total. All comparisons use matched integers.

* With the reproduced A counterexample fixed, test the following
  four claims **together** on MIN/MAX. B misses recovery. AB meets
  recovery. AB misses P. G meets retention. Thus under these
  criteria the pair can be necessary for recovery among rollbacks
  while no pure rollback meets retention. Output mismatches do
  not give evidence for timing misses. Use valid responses of all
  required builds. Missing responses bar the timing conclusion.
  Make no claim that G is unique.
* On LEFT JOIN, A is the only nonempty rollback and has a
  deterministic counterexample. Test that G meets retention.
* Run 16 fresh matched confirmation requests and 20 further
  assessment requests with the **same** version sets. MIN/MAX
  uses H, C, B, AB, G (80 confirmation executions). LEFT JOIN
  uses H, C, G (48). A and Fixed already have separate functional
  checks. Do not measure them in these blocks. The costs exclude
  the earlier studies, builds, functional probes and assessment.
  There is no selection pilot or repeat attempt.
* Require at least 12 of 16 votes for **every** condition in a
  case and at least 11 of 20 for independent assessment support.
  Count the conjunction at each phase and show every marginal
  vote count even if it fails. A single false marginal majority
  suffices to invalidate that case's conjunction. With i.i.d.
  requests its probability of passing confirmation is at most
  2517/65536 (the upper tail from 12). This is per case, not
  simultaneous across cases. We do not assume those conditions
  hold on the shared machine. Also report the intersection
  count across conditions on the same rows. It need not reach
  either cutoff. No inference about joint probability follows
  from separate majorities.
* Repeat as a descriptive check with virtual-machine step
  counts in place of elapsed time wherever available. Do not
  use it to promote or substitute for a failed timing result.
  Report per-stage medians, paired ratios, discrepancies and
  the complete upstream and generated test results separately.


## Feature coverage check after the default Tcl run

The two builds and the original separate Tcl panel are complete.
The fresh timings have not started. Default compilation covered
all 16 LEFT JOIN test files and 25 of 29 MIN/MAX files.
Both default versions reported zero errors in each of the four
other files but no named pass. In whereJ.test the script requires
STAT4. In wherelfault.test, wherelimit.test and wherelimit2.test
the bodies require UPDATE_DELETE_LIMIT. These requirements also
appear in test conditionals in the introducing tree.

As a separate compatibility check, build MIN/MAX again on both
sides, passing
`OPTS=-DSQLITE_ENABLE_STAT4 -DSQLITE_ENABLE_UPDATE_DELETE_LIMIT`
to the original Makefile. This supplies the options both to
the SQL grammar generator and to the C compiler. Run the exact
same 29 files on both builds. Record the change in coverage on all
files and compare the new builds only with each other. Do not
merge the two configurations or change the original timing or
behavior verdicts on the strength of this post hoc comparison.


## Results

### Finite behavior checks

All four builds succeeded. Each original binary and amalgamation
matched the earlier study. The [MIN/MAX guard](../results/guarded/minmax-b8ba2f.diff)
adds a loop over the levels of the chosen query plan. The
[LEFT JOIN guard](../results/guarded/leftjoin-view-198b3e.diff) changes
one condition. These patches apply only to the pinned trees.

Both A counterexamples reproduced on the timing binaries.
On the three probes of each example G agreed with the independent
answer. Across 4,964 [query executions](../results/guarded/queries.json),
the small reproductions still count separately from the directed
tests. Every build agreed on the published queries. Rows below
count differences **from the computed expected answer**. The
directed totals for MIN/MAX and LEFT JOIN are 320 and 216.

|Case and version|Old panel of 132|Three probes|New directed panel|Total differences|
|---|---:|---:|---:|---:|
|MIN/MAX, installed|8|0|0|8/457|
|MIN/MAX, A|29|3|19|51/457|
|MIN/MAX, G|8|0|0|8/457|
|MIN/MAX, Fixed|8|0|0|8/457|
|LEFT JOIN, installed|0|0|0|0/353|
|LEFT JOIN, A|8|3|42|53/353|
|LEFT JOIN, G|0|0|0|0/353|
|LEFT JOIN, Fixed|0|0|0|0/353|

Neither G introduced a new answer difference. All eight MIN/MAX
exceptions occur on earlier outer-join probes in the installed
version as well. B, AB and H also have the same eight differences.
Successful checks cannot eliminate the possibility of a wrong
answer on another input.

On the [default Tcl runs](../results/guarded/tests.json), both
LEFT JOIN versions passed 3,050 named checks with identical names
and order in 16 files. Both MIN/MAX versions passed 6,111 named
checks, with exact coverage on 25 of 29 files. In the [separate
option build](../results/guarded/options.json), 28 of 29 files
have matching complete passes. Of 7,103 named passes on each side,
992 occur in the four files not exercised by default. In
wherelimit2.test, cases 4.2 through 4.5 failed identically on both
versions, including an expected query rejection that did not occur.
We retain the lack of a passing comparator.

### Timing results and limits

All 576 processes completed and returned the expected rows and
digests. These are [matched observations](../results/guarded/study.json)
on 36 newly constructed data sets per case.

|Case|Required condition|Confirmation, need 12/16|Assessment, need 11/20|
|---|---|---:|---:|
|MIN/MAX|B misses recovery|16|20|
|MIN/MAX|AB recovers|10|17|
|MIN/MAX|AB loses the P limit|16|19|
|MIN/MAX|G meets retention|11|12|
|MIN/MAX|All four in the same request, diagnostic|6|10|
|LEFT JOIN|G meets retention|13|17|

**Only LEFT JOIN passed the original test.** On MIN/MAX,
G met the relative saving and total cap 16 times each,
the Q and P limits 13 times each, and the complete conjunction
only 11 times. The apparent large speedup is insufficient.
No statement about the necessity of AB passed the timing test.

These medians are from assessment. Ratios use the installed
time divided by the alternative, paired per request before
taking medians. The two timings in an operation include all
prescribed repetitions. Absolute job medians need not have
the reported ratios.

|Case, version|Median job ms|Job ratio|Q ratio|P ratio|
|---|---:|---:|---:|---:|
|MIN/MAX, installed|325.955|1|1|1|
|MIN/MAX, B|319.782|0.98|0.98|0.878|
|MIN/MAX, AB|35.400|9.77|523.72|0.020|
|MIN/MAX, G|1.371|235.84|500.15|0.858|
|LEFT JOIN, installed|1,622.789|1|1|1|
|LEFT JOIN, G|9.121|192.75|403.41|1.031|

Using virtual-machine steps every condition passed on all
requests. For example, the MIN/MAX median P count was 5,120
on C and G but 2,513,240 on AB. The median Q count changed
from 20,577,280 on C to 2,000 on G and AB. For LEFT JOIN,
the median Q count fell from 293,341,635 to 380,070. P used
380,070 in both versions. Bytecode steps omit other work and
noise. They cannot override elapsed times.

### Comparison to the later repairs

After locking both G changes and completing the measurements we
inspected the corresponding code in the archive's later revisions.
The [upstream MIN/MAX change](https://github.com/sqlite/sqlite/blob/41d01407ea19c94411bae520d1f7db56388f2c69/src/where.c#L113-L126)
uses a separate routine, searching from the inner loop for an
IN loop's next-key label. Our change leaves the installing
version's path in place if a loop has either IN flag. The
[upstream LEFT JOIN guard](https://github.com/sqlite/sqlite/blob/80511f32f7e71062026edd471913ef0455563964/src/select.c#L3865-L3868)
can skip a null check for more columns of the substituted
cursor. We make no claim of novelty for the engine changes
themselves. The [layout check](key-layout.md) explores a
specific consequence of this difference.

### Reproduction

First follow [DBRegress](dbregress.md) through building the
original binaries. Set the pinned data and build paths with
`--data` and `--original` if they differ from the defaults.
Use a clean work area with bubblewrap, GCC and one assigned
logical CPU. The TCL commands rebuild old releases from source.
Keep the original permissions and digest checks.

~~~sh
taskset -c 0 python scripts/guarded_build.py
taskset -c 0 python scripts/guarded_tests.py
taskset -c 0 python scripts/guarded_queries.py
taskset -c 0 python scripts/guarded_trial.py
python scripts/guarded_study.py
taskset -c 0 python scripts/guarded_options.py
~~~

The archive supports recomputing verdicts without building or
executing SQLite. It includes the exact two source files to let
the reader regenerate the patch independently of benchmark access.

~~~sh
for panel in build tests queries options study
do
    python scripts/guarded_${panel}.py --out results/guarded --verify
done
python -m pytest tests/test_guarded_source.py tests/test_retention.py
~~~

Elapsed time for the four default builds, Tcl tests, query panel,
timed trial, study and extra option panel was about 425, 21, 73,
108, 1 and 163 seconds respectively. Rebuilding the original
history is additional work. These are shared-machine costs.

