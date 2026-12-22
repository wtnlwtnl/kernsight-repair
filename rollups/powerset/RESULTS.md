# Two equally large matches lead to different decisions in #162859

[Exact rosters and inputs](README.md) · [Original plan](PLAN.md) ·
[All comparisons](results/) · [Follow-up implementation](../repair/reexports/README.md)

In [Rust #162859](https://github.com/rust-lang/rust/pull/162859)
both B ([#162543](https://github.com/rust-lang/rust/pull/162543))
and C ([#162712](https://github.com/rust-lang/rust/pull/162712))
matched four of fourteen service increases. None of the four matched
by B was also matched by C. D matched three more. Hence, seven extra
matches are available beyond either leader. The service results by
themselves give the same answer about additional coverage.

## Triggering a decision by selecting workloads

Suppose the investigator protects only the keys matched by a best
single member. On each protected key the candidate must cost at most
100.2% of the locally built parent. We count one edit for each PR
removed, allow any subset and use the median of three processes per
configuration and build. Each row below uses exactly the same compiler
measurements. Only the inputs to be protected change.

| Required keys | Feasible out of 16 | Fewest removals | Also require the upstream documentation test |
|---|---:|---|---|
| Four matched by B | 8 | Remove B | Infeasible |
| Four matched by C | 16 | Leave the merge unchanged | Leave the merge unchanged |
| All eleven with matches | 8 | Remove B | Infeasible |
| All fourteen alerts | 8 | Remove B | Infeasible |

See [all protection sets](results/protection.csv), including the additional
four improvements and other tolerances. Requiring all 14 increases
yields the same cost-only optimum with the most adverse pairing of
repeat counts, replacing the merge with the separate rebuild or omitting
one benchmark name at a time ([checks](results/stability.csv)). The
first two rows highlight the consequence of choosing workloads by the
leading match. If an engineer already requires all fourteen,
the search for a minimum removal can proceed directly.

## Three configurations explain the decision

These are the only entries where W exceeds P by over 0.2% locally.
The reduction from removing B uses W as its denominator. Percentages
are rounded only for display.

| Key | Workload | Archive match | W vs P | Saving from removing B |
|---|---|---|---:|---:|
| 184 | Hello, incremental check after patch | None | +0.319% | 0.349% |
| 185 | Hello, unchanged incremental check | None | +0.944% | 0.975% |
| 295 | issue-88862, initial incremental check | B | +0.323% | 0.370% |

For each of these keys every version keeping B fails the cap and
every version removing B passes. Any one of the three is sufficient
to recover the same set of cost optima. The [checklists](results/checklists.csv)
also cover all 16,384 subsets of the original alert set. Omitting all
three exceeded configurations gives 2,048 such subsets. Each admits
the unchanged merge. The other 14,336 require removal of B. The
two Hello configurations illustrate the cost of focusing only on
the matched inputs, even though the optimal removal for the full
union happens to cover those two configurations.

A matching removal can also save work when there is little need
to act. On key 14, removing B saves 0.712% of W, even though W exceeds
P by only 0.023%. On C's four matched keys, all from `tt-muncher`,
the local W used fewer instructions than P. Removing C raised the
cost on each. See [median effects](results/movements.csv),
[relative removal rankings](results/removal_ranks.csv) and
[all paired substitutions](results/substitutions.csv).

## What a direct search would do

The [bisection replay](../controls/BISECT.md) used the measured results
for each prefix and checked whether the removal worked on the full
version. Under the cost constraint alone, all 24 possible orders led
to the same optimal single removal at 0.2% in four or five queries.
Using a single run for the search and scoring it on the three-run
medians gave the same choice ([all orders](results/bisect_summary.csv)).
There is no advantage in the final cost-only decision over bisection
here. This comparison requires the ability to build arbitrary
subsets. The isolated service builds alone cannot supply every such
query.

## Why the same choice can fail as a repair

Rust issue [#81893](https://github.com/rust-lang/rust/issues/81893)
concerns the documentation carried through intermediate reexports.
The eight versions retaining B recovered `foo bar baz` in the test.
All eight omitting B recovered only `foo baz`, despite preserving the
link to the correct structure ([rendered summaries](results/builds.csv)).
Even the most favorable of the eight retained-B versions needed
a cap of about 0.9425% on all fourteen keys, limited by key 185
([thresholds](results/critical.csv)). At 1% no edit was required.
These are outcomes on this build and test. They do not indicate
which policy Rust should adopt.

There were 16 subset builds and one repeat build with the same
compiler driver hash as the complete merge. The 918 measured
processes cover 18 configurations, including four separately
protected improvements. All of them are from one batch.
