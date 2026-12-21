# Can pre-merge measurements help a later investigation?

[Revision identity](PLAN.md) · [Complete-panel replay](REPLAY.md) ·
[Additional comparisons and bounds](BOUNDS.md)

A trial on a different integration base cannot replace a missing
post-merge comparison. It can change which member one investigates
first. We tested that distinction retrospectively. The replay and
the expansion to incomplete cases were planned at different times,
after the original analyses.

## Exactly what was available

We identified a pre-merge report by the creation time of the rust-timer
comment attached to the member PR. A member can have several reports.
We rejected a report for a different PR head even when the PR number
matched. The [member file](members.csv) lists unrolled commits and
their PR heads. The [reports](reports.csv) record comment IDs, dates,
reported reference and trial versions, the two actual Git parents,
change statistics, the reason for exclusion and whether the report was
selected. Headings give a coarser, PR-wide signal. A comment's link is
`https://github.com/rust-lang/rust/pull/MEMBER#issuecomment-COMMENT`.

| Audit step | Complete rollups | All flagged rollups |
|---|---:|---:|
| Rollups in scope | 73 | 177 |
| Member positions | 831 | 1,897 |
| Earlier reports | 236 | 367 |
| Different PR revision | 170 | 255 |
| Same integration parent | 0 | 3 |
| Duplicate report | 1 | 2 |
| Qualifying reports | 65 | 107 |
| Latest per qualifying member | 65 | 106 |
| Valid service comparisons | 65 | 105 |
| Rollups with at least one comparable pair | 39 | 73 |
| Comparable pairs of member and configuration | 1,516 | 1,773 |

The two groups of 73 rollups overlap in 39. One selected comparison
returned an empty service table (#167431 in #167442). We kept that
record and did not fall back to another report. See [service
sources](sources.csv) and [raw numbers](measurements.csv). Counts from
the earlier and later trials are compared against their respective
parents. Approval dates and published comments are mutable, and the
current service thresholds need not match historical ones.

On the 1,516 paired observations from complete panels the joint counts
are as follows. Each measurement can be shared by many related keys.

| Earlier increase flag | Later flagged | Later unflagged or opposite |
|---|---:|---:|
| Yes | 330 | 7 |
| No | 64 | 1,115 |

Of 394 later hits, 378 rose earlier. Of the 43 later hits outside
the roster-first best on comparable pairs, 31 also flagged earlier.
The latter 31 belong to six of the eight positive rollups with an
earlier comparison for an additional hit. The same six events meet
the test for all tied best choices. For example, [the last review build
of #165047](https://github.com/rust-lang/rust/pull/165047#issuecomment-6762209879)
flags three keys within the #165760 report. Two of the three flag
again on the same-head build with the new parent. This is conditional
agreement among selected comparisons. It does not estimate a diagnostic
accuracy rate.

## Use in a search

In a fixed roster, break ties by the existing path order. Availability
promotes a PR that was measured on any key in the current report.
Aggregate promotes a mixed or regression heading. Overlap orders
by how many keys in the report also had a flagged increase on that
PR in review. Any overlap uses just the presence bit. The raw rules
replace the earlier relevance decision with a fixed fractional rise.
Greedy overlap uses only keys still unaccounted for after each probe.

On complete panels, at one query the mean fraction of flags covered was
25.51% for path, 29.05% for availability, 32.04% for the aggregate heading,
36.19% for any overlap and 37.22% for overlap count. A different question
is how much evidence one misses by stopping at the first nonempty
result. Both path and overlap left some attainable evidence undiscovered
in 35 of 73 rollups. #165760 is the loss at budget one. The path choice
matches 35 keys. Overlap prioritizes #165569, which matches 21.

For the paired missing-data bounds, give each unobserved member--key
cell one unknown binary value shared by both orders. Compare the
coverage of the two prefixes for that key. Suppose the right prefix
already has a known hit. Then the left cannot gain on this key. If the
right has no known hit, the left can gain when it has a known hit or an
unknown cell outside the right prefix. A key with a right hit and no
possible left hit necessarily contributes −1. All remaining keys can
tie at the upper endpoint. Reverse the roles and negate for the lower
endpoint. Keys and events have no constraints between them under this
model. The endpoints can be attained simultaneously.

| Fixed probes | Overlap minus path, all 177, percentage points | Identical probe sets |
|---|---:|---:|
| 1 | +4.09 to +6.91 | 157 |
| 2 | +2.01 to +3.71 | 165 |
| 3 | +1.10 to +2.80 | 168 |
| 5 | +1.68 to +2.24 | 170 |

Only 20 first choices differ. In three of those, missing data can
still affect the difference. Against the aggregate heading, the
one-probe contrast is −1.25 to +6.09 points. The corresponding range
against availability is −7.99 to +16.30 points. Using any overlap
instead of the count changes the first choice once in 177 rollups.
These finite-sample results justify testing the simple alternative.
They cannot establish the superiority of a complex ordering strategy.

## Can cheaper information decide where to begin?

The [timing audit](CHRONOLOGY.md) revisited the public records for
all 367 reports, plus 15 in the [separate week](../later/README.md).
Each [record](../context/chronology.csv) has the bot identity, content
and creation checks, updated time and edit information. All 382 matched
the original bot and content. Two update times differed from creation.
No report had a recorded last edit, and the last updates preceded the
corresponding merge. This supports message availability. Information
derived later from service counters is still a reconstruction.

An earlier bot warning signals possible performance risk from batching.
Of the 106 selected original reports, 29 used `rollup=never` and 23
`rollup=iffy`. The implementation [decides between the two modes](https://github.com/rust-lang/rustc-perf/blob/ee091931ffa5a28947ea277053ad1545aaadad9e/site/src/github/comparison_summary.rs#L221-L230)
based in part on how many benchmarks changed. We cannot infer the final
approval decision from a warning. The study can only observe PRs that
entered a rollup.

| Comparison order | Mean coverage after one query on 73 | Shared flag count minus this order on 177, points |
|---|---:|---:|
| Roster | 22.56% | −33.10 to +49.01 |
| Churn | 21.92% | −13.55 to +27.13 |
| Path | 25.51% | +4.09 to +6.91 |
| Same-revision test available | 29.05% | −7.99 to +16.30 |
| Same-revision directive | 30.13% | +1.09 to +5.61 |
| Same-revision heading | 32.04% | −1.25 to +6.09 |
| Any shared flag | 36.19% | +0.42 to +0.42 |
| Shared flag count | 37.22% | 0 |
| Either warning on any revision | 34.13% | −4.49 to +10.76 |
| Latest heading on any revision | 38.93% | −9.74 to +9.46 |

The oldest or newest test on a PR may concern a different head.
A heading on such a version can still be useful for prioritization.
Among the 73 complete cases, the count rule wins seven and loses
thirteen against the latest heading. In the full 177, their first
choices differ 43 times, 18 with unresolved coverage differences.
The interval in the last column compares each rule directly with
the count rule. In the article figure the reference is path order.
These ranges need not add because unknown values in a shared member
are the same on both sides. The roster and churn contrasts were
added for context after the timing analysis.

The count rule changed 20 choices relative to path. Of these, 11
already carried the stronger directive on the selected report. On
the remaining nine, four gains are certain but three comparisons
are unresolved. The mean difference on these nine ranges from
−2.78 to +52.78 points. This evidence does not establish that
fine-grained matching should replace reading the review summaries.

[Event decisions](../results/chronology_pairs.csv) · [Bounds](../results/chronology_limits.csv)

## Recompute

After the [main archive analysis](../REPRODUCE.md), run

```sh
python -S src/earlier.py
python -S src/promotion.py
python -S src/chronology.py
python -I -S src/independent.py
```

The last command uses neither ordering nor bound functions from the
other two. It rebuilds the priorities and enumerates all binary choices
of the missing cells in the union of both prefixes, separately for each
key. It checks all 7,080 paired comparisons. `python src/summarize.py`
also calculates event and week bootstrap intervals for each endpoint
with numerical dependencies installed. The intervals quantify variation
under resampling and differ from the range of possible completions.

[Paired flags](../results/prior_pairs.csv) ·
[Event counts](../results/prior_panels.csv) ·
[Queries](../results/prior_replay.csv) ·
[Complete replay](../results/prior_summary.csv) ·
[Order pairs](../results/prior_bounds.csv) ·
[Missing data](../results/prior_limits.csv) ·
[Resampling](../estimates/prior_uncertainty.csv)
