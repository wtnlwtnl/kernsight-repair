# Can a completed run exceed its old step limit?

## Direct metadata check fixed before retrieval

The [two-month overlap](observed-timeouts.md) with GHARuns produced
no fully matched observation on a strictly isolated increase or
removal of a step deadline. We know the original workflow counts,
the [commit screen](timeout-rationale.md) and the results on nested
step headroom. Here we keep the complete March 2026 workflow
history frame and query the GitHub public Actions metadata for
the exact revisions. We have not inspected workflow runs for this
follow-up. The [archived job transitions](../results/workflow-history)
fix both limits. A **step change** is the unit. Include each of the
784 strict increases and removals in 636 job pairs. Query only
those with a literal job identifier and an explicit literal step
name. There are 81 repository–revision pairs with such a target
in 50 repositories. Multiple steps can share a revision.

1. Use the public listing of workflows filtered by the exact
   commit SHA and push event. Also check pull_request separately
   as a secondary comparison. Pull requests can run merged code.
   Do not combine them with pushes. Order repository and SHA
   lexicographically. Use only the first page of up to 100 runs
   by event as exposed by the connector. Query a single run
   per exact file, choosing the lowest run ID among completed
   first attempts on the event and exact head SHA and path.
   If matching both source and output names is impossible skip
   the target and report it. Use exact case-sensitive file and
   name matches. No branch inference.
2. Keep completed first attempts only. Count job results only
   on a complete first page, conservatively rejecting pages
   at capacity without a total. Require exactly one job by
   static display name or default key. Then require a unique
   step by name. Require the observed name to be unique in the
   source as well for the principal count. Use the corresponding
   workflow blob in the pinned [MSR follow-up](workflow-history.md).
   Do not expand expressions or strip suffixes for matrices.
3. Require completed successful jobs and steps, ordered nonnegative
   nested timestamps, and job IDs and run identities matching the
   query. A witness uses at least two seconds beyond the old step
   limit while finishing at least two seconds before the outer limit.
   Report also whether it fits a new step limit when present.
   Preserve counts of zero-length observations, status losses,
   absent metadata and job and step mismatches. Neither a missing
   record nor a timeout counts as a completed witness.
4. Use a rate-limited read-only pass. Do not request logs, artifacts
   or credentials. Do not run workflows. Preserve a small projection
   with public IDs, lookup dates, statuses, hashes of literal names
   and timings, with no personal profile fields. Keep failures
   separate from empty pages. Allow retries for transport errors.
   A connector that does not expose public metadata can be replaced
   by the documented unauthenticated public endpoint subject to its
   availability and limits.
5. Interpret a hit as a numerical conflict in one execution only.
   It does not show that the platform would enforce the old value
   at an exact instant, that a particular patch is required or that
   the edit was prompted by a regression. Retention, availability,
   changing schedules, action definitions, event types and display
   names limit coverage. Do not infer frequency from the subset.

## A separate sample at recent commits

On 20 December the historical pass had returned no runs for
80 push queries, with one missing target. Even a previously
observed job list on the exact SHA of tphakala/birdnet-go
(run 23355222705 in GHARuns) was no longer available to the
connector. We have not seen results for the recent screen below.
It is intended to test whether we can observe the phenomenon at
all, with no estimate of its frequency. Do not pool these
opportunities with the historical cohort.

Take the first 20 GitHub commit-search results by best match
for each of these five public queries. Append
is:public committer-date:2026-11-01..2026-12-15 to each.
The start follows the end of the smaller CI timeout search.
The end allows five days for an execution.

* "step timeout" "increase"
* "step timeout" "bump"
* "timeout-minutes" "step" "increase"
* "timeout-minutes" "step" "raise"
* "step-level timeout"

Keep the ordered search results. Take one observation per
distinct SHA, at the first reported repository. Record forks
and inaccessible files as retrieved, without replacing them.
For every directly modified, non-renamed YAML workflow examine
both snapshots against the first parent. Limit to workflow
paths and literal, unambiguous timeout settings as in the
first study. Use safe parsing only and no execution. Record
file hashes, query identities, selection status and job/step
matching information. Do not retain file contents in the
repository. Treat unlisted files and unsupported structures
as unavailable, never as unchanged. Describe network failures.

For strict changes require the exact parsed job other than
step timeout settings, as before. For a secondary test match
a literal step name unique on both sides with the same action
or command and parameters, within the same job key at the
same explicit numeric outer limit, without requiring the job
skeleton to be identical. Keep the old step limit strictly
below the outer limit. Keep only increases to a strictly
nested limit or removals. Report a looser diagnostic allowing
a command change separately. Require a unique literal observed
step name, a unique static job name on the new workflow and the
same run, time and status rules above for all comparisons.
Inspect exact push and pull_request heads separately. A
missing page or incomplete job list cannot demonstrate a
witness. Report when a complete job is unavailable even
if a step status alone looks promising.

## Results on 20 December 2026

The exact-revision study supplies **no example of an overrun**.
It also shows why a count over all edited files would be misleading.

* History. Of 784 strict increases or removals, 186 had both
  literal names. Two had a name collision, leaving 184. Of 81
  repository–revision requests per event, 80 returned empty
  lists and one returned 404. This left 183 unique-name
  candidates without matching runs, and one with a lookup
  failure. None furnished a timing. Retention and connector
  visibility are both possible explanations.
* Recent. The five searches produced 100 distinct commits in 97
  repositories. 72 changed one or more existing workflow files.
  All 195 pairs were retrieved. 194 were parsed, with 163 pairs
  of jobs having the same explicit outer limit. Eight named
  step changes in seven revisions met the broad definition.
  Six of these left the step command intact. In this sample
  all six also passed the strict test.
* Of the six strict targets, two push listings lacked the file,
  one lacked a completed first attempt, one had an unsuccessful job,
  one had an unsuccessful step in a successful job and one yielded
  usable times. The latter [job](https://github.com/povio/pyro/actions/runs/46969395228/job/143779635887)
  took 446 seconds of 2,700. Step 6 used 82 seconds, below
  **both** the previous 900 s and new 1,200 s. No strict
  change had an eligible pull-request run.
* Of the two other targets with changed commands,
  [one push](https://github.com/laviniamoraru28-creator/money-quest/actions/runs/44033506867/job/133870889296)
  yielded 846 s for step 19 with old and new limits of 1,200
  and 1,680 s respectively. The job took 1,373 s of 3,300.
  The other target had no exact push. There was one matching
  pull-request run in this broader comparison. Its job failed.

The GitHub connector exposed counts of recent runs but omitted
file paths and attempts. Its job result lacked timestamps. The
documented public REST listings were used for **all** seven
recent targets and both events. The run totals agreed (11 push
and one pull request). For four selected runs we obtained
complete listings covering 25 jobs. No measurement is zero-length.
Edited limits, observed durations, and a claim that an alternative
version would meet the limits are three different observations.
Even the first of these is selected here. No rate over projects
or causal estimate follows.

## Recheck

~~~sh
python scripts/late_study.py --out results/late-steps --verify
python scripts/recent_limits.py --out results/late-steps/recent --verify
~~~

This recomputes matching and losses from the [projections](../results/late-steps/).
It cannot attest to unobserved jobs. To recheck the older static
names from the [original archive](workflow-history.md), add
--tar /path/to/workflows.tar.gz when running scripts/late_sources.py
with --out results/late-steps --verify. For the recent selection,
supply --raw /path/to/blobs to the second command above, using
one raw file per Git blob ID in recent/files.json. The
comparison uses the first parent and file path in
recent/commits.json. Scripts check the Git object identifiers.
An optional new live pass uses
~~~sh
python scripts/late_public.py --out runs/new-actions
~~~
It never overwrites existing results. A fresh pass can differ
because metadata can disappear or new attempts can run.

