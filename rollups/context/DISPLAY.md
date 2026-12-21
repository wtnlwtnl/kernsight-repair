# What can a reader recover from the bot's own summary?

21 December 2026 UTC. This is an exploratory extension after analysis
of both windows and reading some rollup threads, including #162859,
#165244 and #165760. In those three threads a command asked for all
members. A bot comment, edited in place, gives counts of regressions on
individual builds. Prospective ordering of new builds and deciding which
details to open after results arrive are different tasks. Compare the
post-result workflow on its own terms. We have not yet tabulated commands
or extracted these counts across the two windows.

## Record the actual workflow

Use the frozen GitHub caches of both rollup cohorts. Retain comment IDs,
types, times and digests, without authors, message text or performance
summaries unrelated to instructions. Use the original cutoff for creation.
Record whether a rollup thread contains a line beginning with an explicit
command to rust-timer to triage all, another triage command, or a build
command. Exclude bot commands and quoted lines. Document other formats
if found. Report counts over all merges, flagged merges, complete and
incomplete panels and those with positive gain. Count any all request
even if another request was made earlier. Code the first request
separately. Compare its creation time with the whole-merge reply. Do
not infer motives, actual reading, elapsed time saved or causal order
from a mutable comment.

## Read only the shown counts

On each complete panel locate results in the structured rollup comment
marked for each member, requiring exact comparison identifiers, then
fall back to a completed comparison reply on the individual PR when the
structured result is unavailable. Use the earliest eligible comment
within each source. Use counts of instruction increases under primary
and secondary, with zero for clear statements of no relevant result or
dash counts. Ignore the sign and size of the mean, the maximum change,
the number of improvements and all other metrics. Preserve unparsed
entries. Compare against all x86-64 instruction increases in that
member's archived comparison, including keys outside the target.
The totals may differ due to workload scope, measurement revisions,
threshold changes, or reporting. Check whether each count at least
covers the matched cells in that category and whether zero total ever
hides a match. Do not fill gaps using hidden measurements.

## Compare attention after results are available

A quick scan consumes all member summaries. A detailed inspection
reveals the member's exact intersection with D. No claim about saving
CI runs. The full comparisons are already published at this point.

* Compare opening details in roster order, path order and descending
  displayed regression count, breaking ties for counts by path order.
  Rank unknown counts last and keep them in the candidate list.
  Compare fixed budgets of 1, 2, 3 and 5, and stopping at the first
  match or exhaustion. Give the frequency and size of lost coverage.
* Try a simple shortcut. Open every member with a strictly positive
  displayed count or missing count. Report coverage and the number
  opened. If the cost of reading one summary is some fraction of a
  detailed inspection, find the break-even fraction against inspecting
  all details, including redundant ones. This is cost arithmetic.
* Also order by how many still-unmatched configurations the displayed
  counts could cover. In each category take the smaller of its count
  and the remaining demand, then sum. For missing counts give full
  remaining demand. Break ties by path order. After each query update
  the unmatched keys. Stop at zero possible gain or exhaustion. Report
  first-query and final coverage, number inspected, and any loss.
  This can be lossless only under a suitable reporting assumption.
  Directly check the assumption and the outcome on each rollup.
* Repeat for the separate later week. Preserve all denominators and
  forced ties. This check also follows inspection of that week.
