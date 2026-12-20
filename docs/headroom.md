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

## Results

Of 144,038 matches on revision, repository and workflow path,
72,392 were completed first push attempts. Of those, 58,991 omitted
the timeout keyword, 203 were outside the parser's scope, 12,487 had
no suitable nested limit and 711 contained one. They supplied 1,495
candidate jobs from 95 repositories. A unique static job name or
default key was available in 1,189. There were 459 job links. Of
3,906 candidate steps, 3,186 had a supported name, 746 had a unique
child match, and 553 met the timing and status requirements.

The principal set has 244 jobs (16.3% of candidates) with complete
timings on 517 steps from 38 repositories. The largest project
accounts for 44 jobs. Neither the job nor any observed nested step
was above its limit in these data. Thirteen jobs had zero recorded
seconds even at their most utilized step. Zero does not establish
that execution took no time.

The median job time was 22.4% of the job timeout. The median of the
maximum step fractions within a job was 4.7%. Nevertheless, at least
one step used a strictly larger fraction than its enclosing job in
71 of 244 jobs (18 repositories, at most 24 in one repository).
Counting all jobs equally gives 29.1%. Averaging within each
repository first gives 32.0%. A step used at least 80% while
the whole job used at most half in six jobs from two repositories.
Five were in one repository. One measured step took 295 of 300
seconds, inside a job lasting 1,667 of 3,600 seconds. This is
an example of near exhaustion on one obligation. It does not
show a timeout or a performance regression.

|Extra time on one step|Jobs of 244|Repositories of 38|Largest contribution|Equal repository mean|
|---|---:|---:|---:|---:|
|20%|2|2|1|0.49%|
|50%|25|2|23|3.27%|
|100%|30|3|24|5.34%|

Both rounding rules yielded the same counts. At 50% the 25 arithmetic
cases came from just two repositories, 23 of 24 jobs in one and two
of seven in the other. The remaining 213 jobs yielded none.
This strong concentration limits transfer. Including incomplete jobs
with at least one timed step gave 251 jobs in 39 repositories.
The three arithmetic scenarios then affected four, 28 and 31 jobs
with no margin. At two seconds the first number dropped to three.
The 71 and six recorded-utilization counts did not change.

## Reproduction

Read [the source attribution and changes](../results/headroom/NOTICE.md).
The [archived inputs, summary and plot coordinates](../results/headroom/)
use the same status conventions as the corrected S36 analysis.
For plotting, use the largest fractional utilization in each
job. The arithmetic flags test all eligible steps individually,
which can give a different witness. Group numbers in the plot file
are local sequential labels. The following commands use the archive
without external requests.

~~~sh
python scripts/headroom_panel.py --out results/headroom --verify
python scripts/headroom_study.py --out results/headroom --verify
python scripts/headroom_points.py --out results/headroom --verify
~~~

To repeat the join, first prepare the workflow histories and the run
projection as in [the revision study](observed-timeouts.md). Use the
same two data directories for the first line below. The second line
performs new range reads of fixed archival job and step columns.

~~~sh
python scripts/headroom_sources.py --data data/workflows --cache data/ghruns
python scripts/headroom_panel.py --cache data/headroom
python scripts/headroom_study.py
python scripts/headroom_points.py
~~~

The two archival releases only overlap in a limited time window.
Version matching can favor workflows undergoing maintenance and
successful named steps have higher visibility. A repository can
appear in the history study, this panel and its sensitivity check.
These counts must not be added to the number of repair trials.
