# How close was the best alternative on the supposedly missing keys?

**Exploratory design, 22 December 2026 UTC.** We know the original
results, the [disagreements between architectures](../results/agreement.csv),
the later week and the one-key repetitions, including the B over A
comparison in each. We have not yet computed the check below. It
addresses a criticism of the binary definition of a match. An alert
and a non-alert could be nearly tied, particularly on a shared low
reference. Filtering the original alerts by magnitude also changes the
population. Here we keep both the keys and the observed flags fixed.

## Question and rule

For **every** member j that could serve as the only candidate, ask
whether some other member i has a match on a key k that j missed
**and** used appreciably more instructions than j on that key.
Use the member counts directly. The historical flags still depend on
the parent P. The new comparison of two actual counts does not.

Take all 73 complete x86 panels in the original interval. Separately
repeat on all six complete panels in the following week. Neither
sample is a new holdout for this check. Let X(i,k) be the service count
for an individual compiler on the common parent. For each j, count
keys k satisfying all three conditions together.

1. Member j did not match k.
2. Some other member i matched k.
3. X(i,k) exceeded X(j,k) by **at least 0.2%** of X(j,k).

Take the minimum of this count over the **whole roster**, including
members with no matches. The winning member may change as the margin
changes. This measures how many of the historical omissions still
have a well-separated alternative even for the most favorable single
choice. It is a descriptive check. It cannot identify a cause, a
useful deletion, a statistical significance level or the true
performance of an unobserved build.

Report both the number of rollups with a positive minimum and the mean
of that minimum divided by the original number of alerts per rollup.
Use integer arithmetic for the inequalities, without rounding. Keep
the service criterion without condition 3, strict direction alone,
and margins of 0.1%, 0.5% and 1% alongside the primary margin. Preserve
the denominator even if no pair qualifies. With condition 3 removed
this must reproduce the exact gain in each panel.

## Corroboration and small examples

On the original interval use two further checks, each relative to
its own no-margin result. In the first, keep only keys with a whole
instruction flag on both x86-64 and AArch64 and full member coverage
on both. Require j to miss both and the **same i** to match both and
to clear the pairwise margin on both. We will not pool distinct PRs
or take the weakest of the two separate winners. The no-margin result
must agree with the lower bound over every resolution of disputes.
In the second, return to the original x86-64 keys. Require only the
original instruction matches, and apply condition 3 on instructions
**and** the paired cycle counts for i versus j. No cycle alert is
required. This is a comparison of two readings from the same service,
not independent confirmation of users' elapsed time.

On each panel at each margin, for a positive result, find a smallest
set of keys that suffice to exclude every single candidate by these
rules. Give one challenger per excluded member, breaking ties in
roster order. Include the raw counts needed to check it. On a zero
result give a member for whom no such key exists. This is a way to
display evidence from the full table after collection. It does not
minimize the number of queries before seeing the table. If two keys
suffice, check if two in different benchmark names also suffice.
Report discrepancies and failures at the level of the panel.
