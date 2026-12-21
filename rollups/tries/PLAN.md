# Before the rollup, on another parent

21 December 2026 UTC. Exploratory check. We already know the primary
outcomes. The member comment collection was originally used to seek
notifications of post-merge triage. We have inspected individual reports,
including three earlier try-build comments on #165047. Its last apparent
try includes the same PR head as the post-merge isolated build. No
cohort-wide pre-merge comparison has been scored.

A member measured by itself against the rollup's parent may already have
been benchmarked in review. To compare it across contexts we need to
hold the PR revision fixed. Counting a posted result for an older revision
would conflate a change of context with edits made in review.

1. Scan all 831 member positions of the 73 complete rollups. Find public
   rust-timer reports of a finished instruction-count comparison created
   strictly before the rollup merge. Links in these mutable reports are
   snapshot evidence of an earlier comparison. Keep report and commit
   identifiers. Exclude post-merge triage notifications. Deduplicate by
   comparison within a member, using earliest creation then comment ID.
2. For both builds require two Git parents, and match the first to the
   reported reference. Require identical second parents, a different
   first parent and agreement of the number of files, additions and
   deletions for both merges. The second parent identifies the same PR
   head. Equal change statistics cannot rule out integration differences.
   Keep all exclusions visible. Select the latest qualifying report,
   sorting by creation then comment ID. Do not replace a selected
   comparison if the performance data are unavailable.
3. Require a contiguous service comparison identifying the same member PR
   and a try build, dated before the rollup. On each x86-64 configuration
   flagged in the rollup, seek the identical six-dimensional key. Compare
   each trial with its own parent using that comparison's service rule.
   Count missing keys. Do not try to match parent instruction counts
   across the two different first parents.
4. Count member--key pairs and rollups. Cross-tabulate earlier and later
   flagged increases on common keys. Among pairs flagged later, report
   earlier agreement by sign and by service flag. For events where the
   later member adds to the original best, count how often the same
   member was also flagged earlier on the same additional key. Report
   separately the stricter condition that coverage exceeds every tied
   best choice, with a possibly different qualifying pair for each tie.
   Retain the original 73 and 31 as the main denominators. Show the
   much smaller denominators with review evidence. Keep one case
   description for #165047 if it qualifies.

Requests for performance runs in review are selective. This check cannot
measure how often an untested PR would transfer or how many later
measurements a prior test could safely replace. It supplements the
cross-platform and fresh-binary checks. It does not add independent
rollups or establish which public results a reviewer actually saw.
