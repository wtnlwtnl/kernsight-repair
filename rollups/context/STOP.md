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
## Results

All figures count detailed comparisons after scanning 831 or 50 summaries.
Every evaluated stopping rule in the first table reached the full
attainable union. A minimum is a hindsight benchmark. The rows giving
the fewest displays alone or the mandatory count alone need not be
sufficient certificates.

| Procedure or reference | Original 73 | Later 6 |
|---|---:|---:|
| Fewest rows displaying all matches, no obligation to rule out more | 110 | 7 |
| Mandatory rows for unmatched categories | 123 | 4 |
| Fewest sufficient, trusting the upper bounds | 175 | 7 |
| All positive or missing rows | 234 | 12 |
| Decreasing total, positive or missing, stopping if all of D is covered | 190 | 7 |
| Uniform order, skipping exhausted categories, expectation | 200.63 | 9.50 |
| Path order, skipping exhausted categories | 193 | 9 |
| Decreasing total, skipping exhausted categories | 182 | 7 |
| Largest remaining capacity | 180 | 7 |
| Fewest sufficient if any one row might underreport | 557 | 40 |
| All rows | 831 | 50 |

The capacity rule meets the trusted minimum in 70/73 original panels.
Compared with sorting by total and skipping exhausted categories it
uses fewer details three times and more once. Thus most savings are
available with simple filters. In #165760 the display counts on the
five positive rows sum to 147. The attainable number of distinct
matches is 135. Four rows suffice to exhibit those 135 but all five
are needed to rule out any further evidence in the stated model.
The capacity rule inspects them in the order #165458, #164217,
#165569, #163992 and #165047. No policy identifies the state of an
unmeasured rollback from these five observations.

The exact uniform expectation follows from the fact that skipping a
row does not change the union up to that point. A row is opened if
for at least one key in its permitted categories it precedes every
other matching member. For any conjunction of such conditions the row
must precede m distinct others and therefore has probability 1/(1+m).
Inclusion and exclusion over keys gives the probability it is opened.
Summing gives the expected number of detailed inspections without
assuming their independence.

Reducing one of 278 positive category counts by one invalidated its
bound 161 times. Reading a row revealed 103 contradictions, but
11 cases in 11 rollups silently lost a match. Replacing one of 233
positive rows by zeros lost at least one match in 100 cases, spanning
65 rollups. The largest loss was 141 configurations. The rule never
visits a row presenting two zeros. A fallback upon finding an
inconsistency cannot repair that blind spot. The later week gave 1/16
and 7/12 lost-evidence cases respectively. The sensitivity assumes
one fault per trial and assigns no likelihood to these artificial faults.

[Per-rollup costs](../results/certificate_costs.csv) ·
[Policy comparison](../results/certificate_summary.csv) ·
[Every simulated fault](../results/certificate_stress.csv) ·
[Fault counts](../results/certificate_corruptions.csv)

The [tests](../tests/test_display.py) enumerate all 729 valid combinations
of permitted categories and hits on three rows with one key in each of
two categories. They compare the optimum with an enumeration of all
open sets and hidden completions, and random-order expectations with
all six permutations. The implementation shares no subset optimization
with that check.
