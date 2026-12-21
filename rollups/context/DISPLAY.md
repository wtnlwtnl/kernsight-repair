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
## What we observed

| Cohort | Rollups | Any command | Triage all | First request after the whole-merge report |
|---|---:|---:|---:|---:|
| Original | 351 | 109 | 81 | 107 |
| With an increase | 177 | 95 | 70 | 94 |
| Complete | 73 | 72 | 66 | 71 |
| Incomplete, with an increase | 104 | 23 | 4 | 23 |
| Complete, with a gain | 31 | 31 | 28 | 31 |
| Later week | 19 | 6 | 6 | 6 |
| Later complete | 6 | 6 | 6 | 6 |

For every rollup with an explicit all request, the first command already
requested all. The timing column uses creation times, among events with
a command and a recorded whole-merge reply. Four original threads had
an edited command, including one complete panel. We cannot recover all
the earlier states of a bot table. For instance, the rollup-wide comment
in [#165760](https://github.com/rust-lang/rust/pull/165760#issuecomment-6788189650)
was created on 11 November and updated on 12 November. Its creation time
does not tell us when the results became available. Counting all requests
describes the observed sampling process. It cannot distinguish whether
a person read the answers.

Of the original 831 comparisons, 807 had usable summaries on the rollup
and 23 on the member PR. One [entry for #164823](https://github.com/rust-lang/rust/pull/166004#issuecomment-6910390338)
still indicated that the build was queued. We kept that row as unknown
in every ranking based on summaries. In the later week all 50 used the
rollup display. The later URLs explicitly select `&tab=compile`. Both
formats require the exact pair of versions and section heading.
For every one of the 880 available displays the two counts agreed with
the numbers of rising instruction flags on that comparison, including
configurations outside the target D. Their being upper bounds on the
corresponding numbers of matches is the weaker fact needed for our
[stopping calculation](STOP.md). A live deployment cannot presume
synchronization. A different version pair or scope should be treated
as missing.

| Details chosen after the scan | Details opened, of 831 | Coverage of D, mean | Panels missing some attainable evidence |
|---|---:|---:|---:|
| Highest total | 73 | 66.75% | 36 |
| Top two | 146 | 79.80% | 12 |
| Top three | 218 | 80.84% | 9 |
| Top five | 348 | 81.40% | 2 |
| First hit in decreasing count order | 131 | 71.78% | 32 |
| Every positive or unknown row | 234 | 81.78% | 0 |
| Recompute remaining capacity | 180 | 81.78% | 0 |

With a detail costing one unit and reading a header costing h, the last
two have costs 234 + 831h and 180 + 831h. They break even against reading
831 full details at h = 0.718 and 0.783. The first-hit policy does not
reach the same coverage. In the later week inspection by decreasing count
through the first hit required six details, missing three matches in one
rollup. Following the remaining-capacity rule took seven details and
recovered all attainable matches. These are post-result comparisons,
conditional on the actual summaries. A tool that has already downloaded
every comparison can compute all the intersections directly.

## Reproduce

From `rollups/` the following commands require only Python 3.11+.

```sh
python -S src/display.py
python -S src/certificates.py
PYTHONPATH=src python -S -m unittest discover -s tests -p test_display.py
```

[Commands](commands.csv) list parsed commands, with their index among
matching lines in each comment. [Display](display.csv) retains the
specific IDs, counts and digests of the parsed sections. If the member
reply is used its update field is absent in the original cache. See
[requests](../results/display_requests.csv), [workflow](../results/display_workflow.csv),
[checks](../results/display_counts.csv), [trace](../results/display_replay.csv)
and [policy summary](../results/display_summary.csv). A missing total is
never counted as a zero. Mean coverage weights rollups equally.

Optional recollection uses the caches from the [guide](../REPRODUCE.md)
and the two regenerated cohort tables. Keep private discussions and
large JSON responses outside the study directory. For fresh caches use

```sh
python -S src/display_extract.py /path/to/main-cache /path/to/later-cache /path/to/new
python -S src/display.py --input /path/to/new --output /path/to/results
```

A discrepancy is possible if comments change. Scope checks stop the
calculation if the command inventories no longer match. Do not silently
combine summaries from new requests with old measurements.
