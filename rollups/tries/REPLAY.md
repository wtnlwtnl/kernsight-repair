# Can earlier review builds guide the next probe?

21 December 2026 UTC. Exploratory follow-up. The [identity audit](PLAN.md)
has found 65 eligible pre-merge reports. We know the earlier primary
results, the review of #165047 and the availability count. We have not
examined overlap or computed replay scores for this extension. Selection
on the availability of review tests can already carry useful information.
Separate that selection from the information inside a test.

* Use the original 73 complete panels and their original x86 instruction
  endpoint. Report the subset with at least one usable review comparison
  on a same key as well. Never count missing pre-merge measurements as
  measured zeroes. Give untested members no evidence-based promotion.
* Path is the original fixed order. Availability moves PRs with at least
  one observed review key from the current set D to the front, retaining
  path order inside each group. Overlap sorts by decreasing number of
  current flags originally also flagged as increases on the corresponding
  review build. Greedy overlap counts only as-yet-unmatched keys, choosing
  afresh after each response from the post-merge member probe. For both
  overlap rules break all ties by the original path order. No trainable
  parameters.
* Compare stopping after the first nonempty response and after exactly
  1, 2, 3 and 5 probes, capped at the size of the roster, using the same
  query convention as the original replay. Show mean cost, coverage,
  missed rollups and wins, ties and losses relative to path. Include a
  comparison to availability. Keep the full-scan reference. Compare
  counts with and without #165760 and the pilot examples. Report the
  membership and scores of each event. If all ordering rules coincide,
  keep the ties.
* Access to the earlier measurements is treated as free at triage. The
  snapshot's rule is applied retrospectively to those builds. Git
  identity is known retrospectively, and some reports may have been
  edited later. The replay cannot prove what the service would have
  shown in the past or estimate the total cost of requesting pre-merge
  tests. The original path, churn, roster and random comparisons stand.
