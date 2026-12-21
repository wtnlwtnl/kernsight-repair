# How robust is promoting reviewed PRs?

21 December 2026 UTC. After the [complete-panel replay](REPLAY.md)
we know the gain of 11.71 percentage points over the original path order
at budget one (11 wins, 61 ties, one loss). We have seen the aggregate
review comment on #165047 and the availability of post-merge builds.
We have not collected review comparisons for the 104 incomplete panels,
used the prior aggregate labels to rank or evaluated the following
bounds. These tests explore the extent to which the result depends on
sample selection, retrospective thresholds or a detailed ranking score.

## Incomplete observations

Apply exactly the same [Git revision criteria](PLAN.md) to all flagged
rollups. Include every x86-64 flag and all known members. A missing
unrolled revision prevents verifying the second Git parent and bars
promotion from that evidence. Record missing metadata. A member with a
verified build identifier but no post-merge result can still be ranked
by review evidence. Keep the proposed order fixed across completions.
Use the original snapshot and current measured keys for ranking.
Review evidence never fills in a missing post-merge cell.

At each of 1, 2, 3 and 5 probes, compare overlap to path, availability
and the aggregate rule below. Use the sharp paired prefix bounds from
[the original missing-data analysis](../src/partial.py) under the same
binary completion on both sides. Report the number of identical probe
sets, the range of the mean difference on all 177, on incomplete panels
only and where at least one prior key is observed. Separate a lower
bound above zero on this finite sample from inferential uncertainty
about another population. Also show the benefit on complete cases as a
cross-check. No adaptive reordering in these bounds.

## Comparators and time

* Aggregate status promotes members whose selected report's overall
  heading at collection time says regressions or mixed, regardless of
  which keys triggered it. It needs no exact matching of alerts and no
  recalculation of historical thresholds. Apply the same path tie-break.
  This controls for already knowing that a PR was considered risky.
* Fixed review thresholds use raw instruction ratios. Replace the
  prior positive service flags by earlier increases of at least 0.1%,
  0.2% or 0.5%, respectively, **without** using the prior relevance
  threshold. Keep the original rollup flags and the post-merge
  evaluation unchanged. Also use a single bit for any overlap instead
  of sorting by its size. Compare each against path.
* Check the original late period separately and exclude all pilot and
  motivating #165760 examples as in the earlier replay. Compare these
  outcomes descriptively. Do not interpret them as fresh held-out
  data. In particular a status can have been edited, the earlier
  comparisons can be recomputed, and test selection can depend on
  expected costs. Keep selection, recorded measurements and use by
  an actual investigator distinct.
