# Is there room for a smarter ordering after reading all counts?

21 December 2026 UTC. Exploratory extension of the [display replay](DISPLAY.md).
We know that 830 main and all 50 later comparisons have usable summary
counts that agree with the number of rising x86-64 flags in the recorded
comparison. In the main panels 233 were positive and one was missing.
The adaptive rule opened 180, covering all attainable matches. Neither
the post-result analysis nor the alternatives here are prospective tests.

## State what can be certified

Use a deliberately weak information model. For each row and each of
primary and secondary, the display gives an upper bound on the number
of target flags matched in that category. A missing value imposes no
bound. Within that condition the hidden identities are arbitrary. In
particular an unseen entry need not match any target. Even if a count
could force a match given more detail on the full suite, we do not use it.
Opening a row reveals its exact intersection with the target. The goal is
to recover the union of matches and rule out additional matches for every
completion of all unopened rows.

A procedure can stop when for every category still having an unmatched
key, every unopened row has upper bound zero in that category. Otherwise
it cannot stop in this model. For any such key and permitted unopened row,
that row could match just this key or no key at all.

A hindsight lower bound on the number of details required is attainable.
All rows with a nonzero or missing bound in a category with an ultimately
unmatched key are mandatory. In addition to those rows, solve set cover
on the other attainable keys they did not already show. Opening that
set provides a certificate. Report its size and compare with the oracle
that only displays the union. Also test the cost if any one arbitrary
row may silently understate a count. On transcripts with no observed
contradiction one must then cover the whole target or open all rows.

## Compare under equal summary information

Use the existing primary and separate later windows. Scan all summaries
in each policy. Compare skipping only zero rows with the displayed
count rule, and the same rule stopped as soon as the whole target is
covered. With the category stopping test, compare ranking by remaining
capacity, path order, decreasing displayed count and uniformly random
order. In a fixed order skip any row with no remaining opportunity and
continue to the end. Compute the random expectation exactly. Compare
total details opened, excess over the minimum certificate, per-rollup
wins and losses versus remaining capacity, and count any missed keys.
Separate the value of using categories from that of ordering by counts.

## Corrupted-count checks

Evaluate failing closed when a displayed count is unavailable. Separately
simulate one outdated underreport at a time on the original recorded
tables, with no reclassification of a service hit. Try (a) reducing one
strictly positive primary or secondary count by one and (b) replacing a
whole summary having a positive count by two zeros. Count per-type trials
and rollups, how often the original adaptive rule would miss a match
after the perturbation and how often opening the affected row detects
a violation. Treat a detected violation as a reason to read everything
and report any remaining misses. These are constructed faults, not
estimated frequencies. Check formulas against exhaustive small instances.
