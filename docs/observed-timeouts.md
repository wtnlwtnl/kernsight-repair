# Did a successful job outlast its former step limit?

## Frozen follow-up

The [workflow history audit](workflow-history.md) concerns nested
constraints. Its full scan has not yet run. We know the overall file
counts and the format, coverage and column ranges of the execution
archive. We have not linked a transition to a run. We have read the
[ICSME 2026 paper](https://doi.org/10.1109/ICSME67971.2026.00100),
including the exclusion of pull requests from job and step details.
Use the [19 October snapshot of GHARuns](https://doi.org/10.5281/zenodo.23458821),
February 1 through September 26, 2026. Public metadata only.
Do not request logs or execute any workflow.

Test one implication of an increase or removal. Can a subsequent
observed step last longer than its previous numerical threshold
while its enclosing job still succeeds inside the same job limit?
The observation window common to both archives is February 1
through March 26, 2026, inclusive, in UTC. Preselect this interval
for both the workflow revision and the run start. The short
interval and exact matches can leave a small or empty sample.

## Matching and denominators

* Use **all** isolated job edits, requiring the structural check
  in the first study. Keep additions and decreases to describe
  coverage. The primary set of opportunities is each step with
  a removed or raised limit, including all unmatched ones.
* Require identical repository, workflow path and commit SHA in
  the workflow history and run record. Limit to push events with
  a completed first attempt (run_attempt equals 1). Do not match
  on the closest date or branch alone. Use the check suite ID to
  identify jobs. Ignore other events. Identify ambiguous suite
  IDs and do not combine them across different target runs.
* Match at the job level by exact static job display name, or
  by job key when there is no name. At the step level use its
  explicit static step name. Require a unique name in each
  observed parent execution. Inspect name equality by digest.
  Do not guess matrix suffixes, expand expressions or infer
  positions from the platform's extra setup or teardown steps.
  Report the number matched at each stage and attrition. A step
  without a matching record remains unobserved.
* Require completed successful job and step statuses and nested,
  nonnegative timestamps. Use elapsed seconds from the two
  recorded timestamps at each level. To allow for rounding, a
  witness needs a step at least two seconds beyond the old
  limit and a job at least two seconds inside its outer limit.
  Display every eligible timing, including small margins. Count
  distinct edited steps with a witness, plus the number of
  successful timed observations if a revision has multiple runs.
* Report the same calculation for the weaker ID/name-plus-action
  match as a sensitivity analysis. Restrict this comparison to
  identical literal step names in the linked versions. Include
  duplicates of the primary cohort in the weak results if they
  qualify. Do not add the two counts together.

A duration above the former threshold indicates a numerical
conflict on this execution. It cannot establish why someone
changed a limit, whether a previous run timed out, whether the
platform would have terminated a particular operation, or
whether a proposed rollback would work. An execution ID alone
is insufficient evidence of a timing. A job without a usable
execution is never counted as a successful test.

## Data collection

The complete processed tables are approximately 15.7 GB. Use
HTTP byte ranges on the pinned Parquet files to read the footer
and the applicable row groups. Eliminate row groups only by
necessary conditions on their min/max statistics. A second pass
can request remaining columns for groups with matching keys.
Preserve positions and content hashes of requests. The partial
read cannot verify the entire file against its published checksum.
Keep the reduced projection, coverage and decision records so an
offline check does not require the original dataset.

## Reproduction

Use the same environment as for [workflow history](workflow-history.md).
Obtain the original workflow files with `python scripts/workflow_fetch.py`.
The first command below selects all exact version candidates without
inspecting workflow contents. The second joins to the recorded edits
and retrieves the relevant job and step rows. Reuse of a completed
row group requires the same selection index and file footer. When
checking a different cohort, use a new cache for both stages.

~~~sh
python scripts/ghrun_collect.py
python scripts/ghrun_panel.py --history results/workflow-history
~~~

The independent offline check reconstructs cohorts from the archived
edits, checks linked IDs on the reduced records, and recomputes all
timings, margins and verdicts. It cannot check missingness in the
original data or prove that the reduced records were complete.

~~~sh
python scripts/ghrun_panel.py --out results/observed-timeouts --verify
python -m pytest tests/test_ghrun_panel.py tests/test_workflow_history.py
~~~
## Results and a coding correction

Inspection of the actual projection revealed lower-case run statuses
and **upper-case** job and step statuses. The original lower-case
check would have discarded every successful timing. We accepted both
enum spellings for child records, added regression tests for both
cases and for skipped, failed and missing results, and ran the
analysis again. The input projection was byte-identical after
decompression. The [study](../results/observed-timeouts/study.json)
and all numbers below use the correction.

|Step or record|Strict, all|Strict, raised/removed|Weaker, all|Weaker, raised/removed|
|---|---:|---:|---:|---:|
|Edited steps|34|27|39|32|
|At least one run at the revision|29|23|31|25|
|First completed push|8|3|9|4|
|Unique suite|8|3|9|4|
|Unique job|4|2|5|3|
|Unique step|2|0|4|2|
|Valid successful timing|1|0|2|1|
|Past the old limit inside the job|0|0|0|0|

**The primary test has no observed denominator for the timing
comparison.** It cannot establish that relaxations were redundant.
All 27 strict opportunities were increases. The six additions and
one decrease are outside that test. The 34 steps arise from
12 file revisions across eight repositories. All successful
observations, without counting the shared one twice, are below.

* In roboflow/rf-detr, the added five-minute limit applied to a
  36-second step in a 55-second job with a ten-minute limit.
* Only in the weaker set, removing a 15-minute limit corresponded
  to a 168-second step in a 179-second job with a 20-minute limit.
  That leaves 732 seconds to the old step limit and 1,021 seconds
  to the job limit.

The first pass selected candidate runs by exact revision without
using the observed changes. The projection for matching includes
14 runs, 91 job records and 71 steps. Parquet column requests for
this study covered 39, 47 and 374 row groups for runs, jobs and
steps, respectively. Repeated requests and separate footer reads
are excluded from the payload sizes in the study file.
