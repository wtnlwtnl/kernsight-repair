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

