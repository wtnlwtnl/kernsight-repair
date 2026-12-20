# Explicit step deadlines inside an existing job

The [first threshold audit](threshold-audit.md) and the
[follow-up on k6](scoped-gates.md) did not establish that steps
acquire or lose deadlines under a persistent job deadline. An
alternative setting is continuous integration. GitHub documents
a [step timeout](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#jobsjob_idstepstimeout-minutes)
that kills a process, and a [job timeout](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#jobsjob_idtimeout-minutes)
that cancels the job. We have read those definitions. We have
not run the following commit queries. This audit concerns changes
to the specification of deadlines. It cannot show how often
timeouts occur, determine service-level objectives, or identify
cases in which a proposed repair would have been adopted.

## Sampling and unit of analysis

Use the public GitHub commit search connector. For each of these
ten projects in the experiments take the first ten commits, or
all if fewer, matching **timeout** in best-match order.

1. pytest-dev/pytest
2. sympy/sympy
3. numpy/numpy
4. pandas-dev/pandas
5. pydata/xarray
6. django/django
7. OSGeo/PROJ
8. duckdb/duckdb
9. pola-rs/polars
10. google/brotli

Separately take the first ten returned commits for each of four
targeted public searches, using the following phrases verbatim
in best-match order.

* "timeout-minutes" "step timeout"
* "timeout-minutes" "step-level"
* "timeout-minutes" "increase" "step"
* "timeout-minutes" "remove" "step"

Append is:public committer-date:2025-01-01..2026-10-31 to each
query. Record the ordered URLs and count distinct commit SHA
values per sample. Mark any overlap. Retain forks. Neither
sample supports a prevalence claim. Counts in the targeted
sample must never substitute for the project sample. The
implementation and inspection here are exploratory and follow
the other threshold audits. They do not change any measured
repair outcome.

## Coding before examining the diffs

Inspect modified YAML files directly under .github/workflows/
between a commit and its first parent. Read the files as data,
never execute a checkout, workflow or expression. Restrict the
positive test to a path that exists on both sides. Compare a
job at the same key and steps with the same unique nonempty
literal id or name in the job. Use that priority. Require an
identifiable retained step rather than a new test. Count only
positive integer literals up to 360 for step limits. Count only
positive integer literals for job limits. An omitted limit and
a data-dependent expression are different. Require the step to
be strictly inside the job limit whenever both are specified.
The default job limit of 360 minutes does not count as an
explicit parent budget.

Report separately a step limit added, removed, tightened or
relaxed within a persistent explicit job limit, and the stricter
subset where that parent number is unchanged. Report how many
positive examples still have the same run command or action
reference and inputs. Record changes to the specification even
when other fields change. Do not infer that another field was
held constant. Record addition or deletion of a step separately
from changing an existing step. Keep indirect, unmatched, missing,
unsupported and unreadable comparisons visible. If a patch is
truncated, do not count absence of a detected change as evidence
of no change. Freeze path, before/after identifiers and file
content digests for paired comparisons. Verify positive examples
against the original files. Group identical transitions to avoid
using copies of the same edit as independent evidence.

