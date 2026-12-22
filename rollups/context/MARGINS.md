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

## Findings

The design above is versioned in
[a416a68](https://github.com/wtnlwtnl/kernsight-repair/commit/a416a68).
Each positive cell below counts rollups. The number of configurations
and the number of rollups are fixed down each column.

| Required distance from a missed member | Instructions (73) | Two architectures (41) | Instructions and cycles (73) | Following week (6) |
|---|---:|---:|---:|---:|
| Flags alone | 31 | 10 | 31 | 1 |
| Strictly higher | 31 | 10 | 23 | 1 |
| At least 0.1% | 28 | 10 | 18 | 1 |
| At least 0.2% | **26** | **10** | **13** | **1** |
| At least 0.5% | 7 | 4 | 5 | 1 |
| At least 1% | 4 | 0 | 4 | 0 |

At 0.2%, the mean fraction of keys still missed even by the most
favorable member is 5.47% on instructions and 1.91% with the cycle
gap added. The latter asks whether **i exceeds j** on cycles. It
does not ask for an increase over P, a change on W or a cycle alert.
Requiring a flagged cycle increase on W and on the matching member
leaves zero of 16 panels, a [different question](../cycles/README.md).
On both architectures together the result at 0.2% was 4.47% of
the 544 aligned keys when giving every rollup equal weight (36 of
544 when pooling). The views reuse the same measurements.

A comparison prompted by the equal totals is in
[margin_overlap.csv](../results/margin_overlap.csv). Requiring a 0.2%
increase over P from W and from the matching members left 26 positives
among 69 eligible rollups. Requiring a 0.2% gap between two members
gave 26 of 73. Only 23 positives coincide. At 0.5% the analogous
counts were 7 of 42 and 7 of 73, with 6 in common. This is one reason
to keep the denominator and the two endpoints explicit.

## What do two configurations show?

For a fixed key k, form a set of PRs j excluded by some qualifying
member i. Any set of keys whose exclusion sets cover the roster shows
that every j misses at least one such key. Conversely if the sets
leave j out, the displayed keys are insufficient to exclude j.
No single key can suffice. If it has no qualifying member it excludes
nobody. Otherwise a matching i cannot itself be excluded on that key.
We test every pair, preferring different benchmark names, with an
exact set cover by dynamic programming as a fallback. On every
positive rollup in every row of the table two keys under different
benchmark names sufficed. Their identity can change as the margin
changes. That empirical result is not a theorem. Three members, each
missing just a different one of three keys, require all three.

For example, on [#165760](https://github.com/rust-lang/rust/pull/165760)
at 0.2% on both architectures, a reader can check two keys. Both
belong to the secondary tier.

* On the optimized incremental unchanged build of `await-call-tree`,
  #165458 exceeded every one of the other 23 members by at least 2.92%
  on **both** architectures. It was the matching member. This rules
  out any of the other 23 as a universal first choice.
* On the full JSON documentation build of `derive`, #165569 matched
  while #165458 did not. On x86 the counts were 1,686,448,996 versus
  1,679,355,855. On AArch64 they were 1,710,690,518 versus
  1,704,368,750. The smaller of the relative gaps was 0.371%.
  This excludes #165458 as well.

This is evidence about the measurements on the service. On a local
source build the documentation effect of #165569 changed direction.
The example certifies a gap in the report. It does not justify
removing #165569.

## Replication

From `rollups/` with only the Python standard library

```sh
python -S src/margins.py
python -I -S src/margin_audit.py
PYTHONPATH=src python -S -m unittest discover -s tests -p test_margins.py
```

* [margin_summary.csv](../results/margin_summary.csv) gives rollup
  results including means and totals. Rule `strict` requires an increase,
  numeric rules are inclusive in basis points.
* [margins.csv](../results/margins.csv) identifies a candidate attaining
  the minimum on each panel and the size and identities of an exhibit.
  On two platforms, any match disputed across architectures counts in
  favor of the candidate and cannot challenge another PR.
* [margin_examples.csv](../results/margin_examples.csv) gives one
  challenge per candidate on each positive panel. `value` and
  `challenger_value` are x86 instruction counts. The auxiliary fields
  give the corresponding AArch64 instructions or x86 cycles when
  required. `gap_bp` takes the smaller margin. The choices use exact
  integer comparisons. Benchmark names and cell identifiers link back
  to each window's archive. The first key in the chosen pair that
  excludes each candidate is used, then the first challenger in
  roster order.
* The [second checker](../src/margin_audit.py) reads the raw count
  archives without importing the analysis. It checks the two-key
  examples against every candidate and the claimed zeros against
  every eligible configuration for the named candidate. This
  verifies the binary results on 1,158 panel–rule combinations,
  including 3,574 challenger rows for the 270 positive combinations.
  These are repeated checks on overlapping data. They must not be
  treated as 1,158 observations.
