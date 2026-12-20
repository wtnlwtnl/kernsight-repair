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
