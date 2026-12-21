# Is a continuation order useful at the same allowance?

Exploratory supplement to [DESIGN.md](DESIGN.md), 21 December 2026.
We have seen the stopping and budget tables. Finishing the path tier
recovers an average 19.43 percentage points over the first-hit rule
and costs 3.33 additional member queries. Those policies give different
comparison budgets. A comparison with the first-hit rule cannot say
whether the next members chosen are more informative than alternatives.

Take all complete x86-64 panels. Fix the exact path-ordered prefix up to
and including its first nonempty result. If there is no such result or
the first match covers D, make no further queries. Otherwise use either

1. one additional slot, if any member remains, or
2. one slot for each remaining member in that first hit's path tier.

Given the same prefix and same allowance, compare the original order
with a uniform random sample without replacement from all remaining
members. Evaluate roster order and descending changed lines too, after
skipping the fixed prefix. For every order, show coverage, probability
of leaving any matched key undiscovered, and the expected cost when
allowed to stop upon matching all of D. Cap comparisons count all
allocated slots even if stopping early would have been possible.

Compute the random expectations exactly. Test on small cases by
enumeration. Include zero-allowance events, then give the number where a
choice is possible. Report paired differences with resampling by rollup
and by week. This compares continuations conditional on the same first
match. It gives no evidence of superiority before the first match.
