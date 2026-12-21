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
