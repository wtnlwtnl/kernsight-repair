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


## Findings

The [ledger](../manifests/ci-timeouts.json) lists the results retrieved on
20 December 2026. In order, the ten project searches returned 6, 7,
3, 0, 1, 3, 2, 10, 5 and 0 commits. The separate targeted sample had
ten hits per query including five duplicate identifiers. There was no
overlap between the samples. The commit file listings matched separate
first-parent comparisons. All 103 workflow comparisons were modifications
at existing paths. We checked all 206 Git blob identifiers, saved the
SHA-256 of each file and recomputed all classifications. No cap on
the number of changed files was encountered and all files parsed.

|Unit|Projects in the experiments|Targeted terms|
|---|---:|---:|
|Distinct commits|37|35|
|Distinct repositories among hits|8|33|
|Commits modifying workflows|8|28|
|Changed workflow files|27|76|
|Matched step occurrences|498|766|
|Commits with at least one qualifying transition|0|8|
|Also requiring the same explicit job limit|0|5|
|Also requiring the same command or action and inputs|0|5|

Eight commits in seven repositories contain 33 qualifying step
transitions. There are 31 additions of a local limit, one removal
and one relaxation. In 26 transitions the outer number, command or
action, and inputs all stayed fixed. This group includes two copies
of an eleven-step patch in the same repository. There are **22**
distinct transitions if the job key, step key, limits and action
signatures are compared without matching file paths or line positions.
The count of distinct before/after workflow file content pairs with
a qualifying change is 16. Repeated changes do not establish demand
in 33 independent projects.

* [K5](https://github.com/asklokesh/loki-mode/commit/a6b98c12e43ab25c29518f361232e40a83ca23c4)
  removes the 20-minute limit on running selected suites. The
  25-minute job limit persists. The commit message discusses a
  serial run estimated at 24 to 27 minutes. Removing the step
  limit does not guarantee that the job will finish.
* [L9](https://github.com/packet-net/pdn-soundmodem/commit/808f72c4ab059c126902210a6d2363dae77635ba)
  adds a 30-minute limit on the release test under an unchanged
  40-minute job limit. The message describes concern about a stall.
* [M7](https://github.com/march-language/march/commit/50b9f24fff45f2b21dd1280de611939fbccd6a05)
  changes the test limit from 20 to 35 minutes and the job from
  35 to 50. The method in the paper follows a fixed rule only
  inside its confirmed range. A larger target change requires new
  confirmation.

Limits expressed indirectly on matched steps were excluded in 16 and
one step comparisons, respectively. Two and seven local changes lacked
a persistent explicit parent limit. Two targeted changes were not
strictly inside the outer limit. There were 356 unmatched step occurrences
on each side in the projects and 217 before and 221 after among targeted
commits. These include unchanged steps without usable literal keys.
In the targeted group, two unmatched prior and 40 unmatched later
occurrences carried a timeout. They were not automatically counted as
removed or added steps. We did not parse arbitrary shell timeouts or
workflow expressions. Equal action signatures compare the parsed values
of run, uses and with. They do not ensure unchanged environments,
dependencies or control flow. An execution timeout protects against
hangs and may censor duration. We evaluate completed replay timings
against soft performance targets. The evidence is of specification
changes only.

From the repository root, run the first command for an offline recount.
The second command optionally fetches public files by exact revision
to repeat the parsing. It does not execute the workflows or resubmit
ranked queries. The host's search results may change over time.

~~~bash
python scripts/ci_timeouts.py
python scripts/ci_timeouts.py --verify-source
~~~
