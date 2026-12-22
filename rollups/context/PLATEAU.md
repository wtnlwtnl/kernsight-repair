# Does a stable number of observed sets support stopping?

## Retrospective design recorded before this calculation

We had already analysed the answers and costs in both windows. This new comparison is exploratory. It was motivated by the observable plateau described in the abstract of [Zhang and Pastore, TSE](https://doi.org/10.1109/TSE.2026.3764386). In mutation analysis a kill set is a set of tests. A hard-to-kill mutant may have a **smaller** nonempty set than another. Adding tests reveals new columns. Here a PR has a set of workload matches, the workload list is fixed and opening a PR reveals a new row. We keep **larger** sets for the question about coverage. We do not implement SPL-k, model defect risk, or transfer empirical claims between the two domains.

1. Use all complete events in the main and later windows separately. Fix the same public order for all rules. Rank by decreasing total displayed increases, breaking ties by path order and placing absent totals last. Exclude a row only if the two bounds and the fixed alert list force it to be empty **before any opening**. An absent summary allows all alerts. The cost is details opened.
2. Stop on the first nonempty result as a reference. Separately track the number of distinct nonempty inclusion-maximal rows, their actual family (ignoring PR identity), and the size of the union of matches. Start counting **after** the first nonempty result. Stop after 1, 2, 3 or 5 consecutive openings leaving the corresponding measure unchanged, including empty openings. If the condition never fires, finish all candidate rows. Use no lookahead, fitted cut or outcome-dependent selection among these rules.
3. At each stop, take the observed union as the answer and subtract the largest observed row to estimate extra matches. Compare the implied binary decision with the complete answer. Report both error directions, wrong union identities, missed pairs, totals and event counts, including decisions not forced at that point. Exhaustion is a valid stop.
4. For **each** target (binary decision, union identities, exact extra count), compute the earliest certified prefix on that fixed order, even the empty prefix. Only score the certified rule for its own target. Cross-check against the existing replays which additionally skip rows rendered irrelevant while reading. No comparison with test-generation budgets or elapsed time.

All bounds in this check are assumed valid. Procedures consuming the full table use the same completed events and exclude no adverse examples.

## Results

[Event records](../results/plateau_panels.csv) · [aggregate counts](../results/plateau_summary.csv) · [implementation](../src/plateau.py) · [tests](../tests/test_plateau.py)

Each cell below reports a total across all 73 complete main events. A wrong union can involve several configurations. A binary answer can still be right in that case. Dashes mean the rule targeted a different question.

| Rule | Reads | Binary errors | Binary answers still open | Unions missing any key | Missed rollup–key pairs |
| --- | ---: | ---: | ---: | ---: | ---: |
| First match | 74 | 31 | 33 | 32 | 173 |
| Maximal count stable once | 143 | 3 | 5 | 9 | 20 |
| Twice | 170 | 1 | 3 | 5 | 11 |
| Three times | 187 | 0 | 2 | 2 | 6 |
| Five times | 208 | 0 | 0 | 1 | 3 |
| Certified binary, fixed order | 88 | 0 | 0 | — | — |
| Certified union, fixed order | 187 | — | — | 0 | 0 |

In [#166924](https://github.com/rust-lang/rust/pull/166924), PRs 164840, 166735 and 166666 left the count unchanged twice. The observed extra was zero, with both zero and one still possible. Opening the last candidate, PR 164898, established one. All binary errors here were false negatives. A false positive is also possible, for instance if two disjoint results are followed by a duplicate and finally a result containing both. Our tests include that pattern.

Checking whether the entire family stayed fixed rather than only its size cost 144, 171, 191 and 209 reads. It did not fix the three, one, zero and zero binary errors. Tracking union size cost 141, 171, 191 and 209 reads and had the same binary errors. In the six later events all stability rules answered both questions correctly. The four maximal-count rules used 8, 9, 10 and 12 reads, versus 3 or 7 with a certificate for the binary answer or the union. Most candidate lists were very short. For the one-step count rule the condition occurred at or before exhaustion in only one of six events.

`triggered` includes meeting the stopping criterion on the last opening. `early` excludes that opening. The aggregate table leaves fields outside a certificate's target blank. Its event table also shows the current unions and answers as counts at that stopping time for auditing. To reproduce the binary cost of 85 elsewhere in the article, additionally skip comparisons as they become irrelevant to the decision. Here all procedures read an uninterrupted prefix of the same initial candidate list.
