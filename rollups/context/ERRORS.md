# Can we still decide to investigate further if a summary is stale?

Exploratory check specified on 21 December 2026 UTC, after the [gain
replay](GAIN.md) and the [faults in the union search](STOP.md). We know
all original answers, costs and fault outcomes for the union. There has
been no robustness replay for the binary decision. In particular, no
summary in the archive has been observed to understate the number of
matches. The following exercise concerns support for a decision under an
explicit error allowance. It cannot establish that deployment requires
this allowance.

## Scope

The only question is whether the complete union exceeds the largest
individual row. Use the same 73 and 6 complete panels with summaries
scanned. Compare three assumptions.

1. All reported bounds hold.
2. The sum of positive excesses of true match counts over bounds, by
   row and category, is at most one. Numerical understatements with
   slack from non-target counts do not consume this allowance.
3. One arbitrary row may violate either or both bounds by any amount.

Unreported counts remain unconstrained and inspected details are exact.
Inspect in decreasing order of displayed total with the previously used
tie and missing rules. When no allowance remains use the same skip rule
as before. With an allowance keep zero rows in the queue. Observed
violations consume the allowance. If an allowance is exceeded the
assumptions have failed. Read everything in that case.

## Check

For each assumption, give sharp conditions for determining the sign
given the information at hand. Check against exhaustive completions on
small panels. For the unperturbed records give the number of inspections
and a hindsight minimum under each of the three assumptions. Also break
down the results by whether there is a gain. Reuse all single decreases
and blank summaries in the earlier experiment. Compare wrong answers,
observed contradictions, full fallback and total openings per trial for
the original rule, with each fault's corresponding protected rule.
No prior on faulty reports, no timing or claims of savings in CI work.
If robustness consumes most of the saving, the practical advice should
favor verification or a direct computation on the full data.

## Decision rule

Let V be the union already observed, m the largest inspected count,
and d the number of target keys. Write c for the largest number of
keys in V that any single unread row could cover if the bounds hold
(the inner maximum in the lower bound for additional coverage). After consuming the
allowance on a detected contradiction, the other bounds must hold.
Apply the [original rule](GAIN.md) on those rows. If nothing is left,
compare |V| with m. With d = 1 or m = d there can be no gain.

Suppose an allowance remains, d > 1, at least one row is unread and
m < d.

* For one excess match, the smallest gain is
  `max(0, |V| − max(m, c + 1))`. No row can take more than one extra
  key in V. A maximizing unread row can take one extra if it misses
  any key in V. Leave the other unread rows empty. With one arbitrary
  row the smallest gain is always zero, since that row could match V.
* A positive gain is possible whenever V is nonempty. Keep any gain
  already present by leaving unread rows empty. If V fits in one
  observed row, add a single unseen key on a new row. With V empty,
  two unread rows and at least one nonzero effective bound are
  necessary and sufficient. Choose an allowed singleton on one row
  and a different key on the other. If neither condition holds, the
  union can never exceed one row. This test is the same for the two
  nonzero allowances.

Stop if all completions give the same answer. The
[analysis](../src/sign_errors.py) computes hindsight minima on the
unmodified records by enumerating subsets of rows with any effective
capacity. Rows with zero bounds have identical empty outcomes. Inspecting
some of those changes a verdict only when the number of pending rows
drops to one or zero. We check both boundaries. With one potentially
arbitrary row and an actual gain, all n must be read.

[Tests](../tests/test_sign_errors.py) compare all three decisions to
exhaustive completions in 855 three-row states, compare minima to
direct enumeration on 144 generated panels and check 4,617 protected
replays on all valid combinations of three rows and two keys in
distinct categories. Another test exhibits a wrong answer when a
second hidden error violates the allowance. An overrun can be detected
only if an inspection reveals it.

## Results

[Unmodified records](../results/sign_summary.csv) give the cost of asking
for protection on data where it was unnecessary. The common summary scan
is excluded. Each row gives totals over the original 73 panels.

| Assumption | Hindsight minimum | Descending total | On 31 with gain | On 42 without | Full scans |
|---|---:|---:|---:|---:|---:|
| All bounds valid | 84 | 85 | 63 | 22 | 0 |
| One excess match allowed | 218 | 230 | 66 | 164 | 11 |
| One arbitrary row allowed | 560 | 569 | 405 | 164 | 42 |

Allowing one excess match adds three openings on the positive panels
and 142 on the others. A reader can still show that two strong,
complementary matches cannot be subsumed by any other member. It is
much harder to rule out an extra match if even a zero row is suspect.
For the six later panels the three totals are 3, 28 and 39 of 50.

In [the constructed trials](../results/sign_stress.csv), reducing one
count by one gave 4 wrong binary decisions in 278 trials with the
unprotected rule. It opened all rows after detecting a contradiction
in 57. The one-count procedure always gave the correct decision. It
opened 576 details in total, compared with 1,109 for the original
procedure including fallback. Assigning zeros to a whole row caused
35 wrong decisions in 233 trials across 22 panels. No contradiction
was noticed under the original rule. The one-row procedure always
gave the right decision, opening 1,546 details against 398. The counts
over trials repeatedly perturb the same panels and do not estimate a
population error rate.

[Inspection orders and witnesses](../results/sign_panels.csv) ·
[Each fault and both answers](../results/sign_faults.csv)
