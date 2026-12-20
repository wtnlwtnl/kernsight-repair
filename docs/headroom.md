# When can a single step exhaust the remaining time?

The [exact revision study](observed-timeouts.md) has no usable strict
timing for a relaxation. That test remains unanswered. This exploratory
follow-up asks a different question that does not require observing a
change in a timeout. Given measured times on successful jobs, does any
local limit leave less headroom than the total?

We have seen the timings and attrition in that study and prepared
a cache of matching workflow revisions. We have not run this wider
selection or inspected its step durations. The procedure below fixes
this analysis before collecting any additional timings.

## Population

Use the same two data releases, dates, workflow-path and modification
or rename filters as the prior execution study. Use the **current**
file at every matched revision, even if the timeouts did not change.
Keep exact revision, workflow path, repository, completed first
push attempts and unambiguous suite IDs. Require a syntactically
supported workflow and a job with a literal positive timeout in
1–360 minutes and at least one direct step with a strictly smaller
positive literal timeout. Use the primary parser. Exclude ambiguous
revisions mapping to multiple snapshots. Retain an attrition ledger.

A measured unit is a unique job execution. Match literal job and step
names to unique observed rows in their parent. Use the job key when
the job name is omitted. Exclude expressions or duplicate names.
Restrict the principal sample to jobs where **all nested steps with
smaller literal limits** have unique explicit static names, successful
completions and valid timing within a successful job. The runner and
source may have other steps. Enforce ordered timestamps as in the
first study. Keep zero durations. A sensitivity analysis accepts a
nonempty observed subset instead. Never impute a duration. Do not
count the same job ID twice. Shared and matrix jobs can go unobserved.

## Observations and a bounded scenario

Let J and L be recorded job and step times in seconds and B and b
their respective limits. Separately enumerate any observations above
their limits. For observations meeting both, compare utilization L/b
to J/B. A value above the job ratio means less proportional headroom
on the step. Also count jobs with at least one step at 80% or more of
its limit while the job uses no more than half of its own limit.

In a separate arithmetic check add 50% to **one** observed step,
holding the rest of the job constant. Count a job once if some
L satisfies both 1.5 L > b and J + 0.5 L <= B. Require two seconds
of margin on each inequality as a rounding check. Also show 20% and
100%, counts of repositories and the proportion averaged first
within each repository. Use exact integer comparisons. Report
coverage and concentration even if there are no cases. Never treat
these arithmetic scenarios as measured slowdowns or instances of
repair. Actual enforced timeouts can interrupt the step and change
the job outcome. Completed records cannot characterize censored
executions or explain why any time budget was chosen.
