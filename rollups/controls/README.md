# Decisions on rebuilt Rust rollups

[Interactive comparison](../interventions.html) · [How to read it](EXPLORER.md) ·
[Selection](PLAN.md) · [Scoring](../DECISIONS.md) · [Measurement procedure](../powerset/README.md)

We measured all 16 subsets of each of three four-member Rust batches.
For each batch, we repeated the whole build as the seventeenth version.
The [fourth experiment](../factorial/README.md) in the interactive
comparison varies four of the 24 members of a larger batch. It is
separate, with 20 other changes still present.

| Question | #162859 | #164224 | #166613 |
|---|---|---|---|
| What did we compile? | [18 inputs](../powerset/menu.csv) | [4 inputs](164224/menu.csv) | [4 inputs](166613/menu.csv) |
| Did the best removal change with the background? | [Comparisons](../powerset/results/substitutions.csv) | [Comparisons](164224/results/substitutions.csv) | [Comparisons](166613/results/substitutions.csv) |
| Which edits passed? | [Choices](../powerset/results/decisions.csv) | [Choices](164224/results/decisions.csv) | [Choices](166613/results/decisions.csv) |
| Which tests determine the outcome? | [Checklists](../powerset/results/checklists.csv) | [Checklists](164224/results/checklists.csv) | [Checklists](166613/results/checklists.csv) |

The inputs to the first batch include four improvements. We keep
those apart from its fourteen increases. The three sets of observations
contain 306, 68 and 68 triplicates, respectively. Each compiler rebuilt
from the whole source had the same recorded executable and library
digests as the earlier whole build. This is an identity check for
the observed packages on this host. Both controls represent cases
with zero additional matches in the archive, chosen after seeing
the first case. Neither is a random draw.

## When numerical errors do and do not change a decision

We tested every two- and three-member version of the three small
rollups on its original alert keys. The [independent calculation](../src/interior_check.py)
reads the 16 sets of triplicates in each rollup. It compares with
the two projection tables and recomputes the binary predictions.
The resulting [summary](results/interior_check.csv) uses all 220
version–configuration pairs, across just three rollups.

| Rollup | Pairs | Outside the two point predictions | Still outside with any repeats | Extra flags from binary union at 0.2% | Versions failing at least one test |
|---|---:|---:|---:|---:|---:|
| [#162859](../powerset/RESULTS.md) | 140 | 71 | 51 | 3 | 6 of 10 |
| #164224 | 40 | 21 | 8 | 0 | 0 of 10 |
| #166613 | 40 | 23 | 18 | 0 | 0 of 10 |

The two predictions use the local parent and whole costs as
[anchors](ENVELOPE.md). We enumerated all 729 assignments of
observed runs to the two endpoints and four additions on each
configuration. The wide interval extends over all these predictions.
For each withheld measurement the range extends over all three runs.
At 0.2%, none of the observed **gaps** beyond the point interval was
as large as 0.2% of the parent. The largest was 0.108% on key 70 in
#162859. This calculation says nothing about whether any one
prediction is within the tolerance.

At 0.2% [taking the union](UNION.md) of local violations of the
retained members gave three extra violations on key 14 and no missed
violations. At 0.1% it missed one on key 70 and gave seven extra
violations. At all four margins the rule correctly identified whether
**every** test passed for each of the 30 versions. The last two rollups
had no failing versions at these margins. A trivial rule also works there.

Use `python -S src/interior_check.py` from `rollups/` after generating
the three sets of tables. The separate [additive fit](ADDITIVITY.md)
asks how well an arbitrary additive model could reproduce all the counts
with access to the withheld outcomes as well. The [balance certificates](BALANCES.md)
can be checked without a numerical optimizer.
