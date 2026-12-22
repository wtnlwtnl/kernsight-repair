# Interpreting the later decrease

22 December 2026 UTC. After the [initial comparison](results/later_summary.csv)
gave 17/28 versus 1/70 at the isolated change and 27/29 versus 11/120
at the rollup, we checked the names. Nine of the 17 decreases were on
`unused-warnings`. All four overlaps with the original leading member
were unavailable at #166264. We will keep the comparison of all 35 B
matches with the remaining 123 as the primary description. The following
analyses are follow-ups to that observation.

* Distinguish absence of a key from a different observed count for
  the same parent. Allow the latter on a separate line using the
  isolated comparison's own parent. Keep unavailable keys in the
  denominator when bounding the two fractions, allowing all assignments
  of missing binary outcomes. For the contrast of rates with different
  denominators, place every missing B key at failure and every missing
  remaining key at success for the lower bound, and reverse the
  assignment for the upper bound.
* Report the exact benchmark names with available B matches and allow
  each name equal weight within its group. Remove `unused-warnings` and
  repeat. Also compare only names with available measurements in both
  groups, before and after dropping this name. A name may still have
  different profiles and scenarios across groups.
* On the same original keys now observed across *all four* changes at
  #166613, count decreases separately for each isolated change and W.
  The other three are contextual comparators, without an assumption of
  inertness. Keep the service decision and the additional 0.2% floor.
  The four-member context check cannot attribute the cost of the later
  full integration or establish why a developer wrote the change.
