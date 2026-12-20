# A deadline decision about the unmeasured requests

## What changes?

Suppose a maintainer has a fixed queue of N recorded requests.
Only n can be inspected in detail. If we issue a rollback rule,
will its timing claims hold on the m = N − n other requests?
Neither the i.i.d. calculation for future traffic nor the bound
for the entire finite table directly answers this question.
For example, take n = 13 and m = 200 with 110 positive votes.
A ten-vote confirmation **always** leaves a tie or worse among
the other 200. Its exact probability is 0.053199 (rounded).
Counting the short batch itself in the denominator changes the goal.

Specify the pilot and candidate rule first. Independently take
a uniform n-subset, without replacement, of this fresh roster.
The target is a strict majority on every timing condition in the
complement. Error means making a report and having **one or more**
of those majorities missing there. The probability is over the
draw, conditional on selection and the fixed roster, per trial.
This is a joint error rate. It need not hold conditional on a
report. Output vetoes still apply, including checks on selected
requests. We make no promise of correct behavior on unseen rows.

Each potential matched row must be fixed independently of which
others we sample. This includes within-request version order,
outputs and times. Arbitrary heterogeneity between rows is fine.
A sealed replay table qualifies. For fresh measurements, sampling
a request must leave all other potential responses unchanged.
Interference between tests, cache effects or choosing consecutive
measurements can break the argument. It gives no guarantee for
the next release or a different queue.

## Counting conditions

Fix the largest coverage labels of the rule. For a singleton
the hit at all deadlines suffices. For a pair use the complete
set of boundary conditions from the paper.

* The default pair must hit at all deadlines.
* Each exception must hit at its maximal set of deadlines.
* Each proper singleton must miss at every minimal set outside
  the covered region.

At the anchor replace each of the latter miss conditions by
the miss on all deadlines, and treat every exception hit as
true. As the level increases from the anchor to the full rule
and then larger radii, each column of voting rows can only shrink.
Repeated columns and ties are allowed. The J = D choice is always
uncovered. Let B be the number of columns, including repeated
ones if convenient. It is fixed before the draw.

## One bound for all levels

Write H(K,r) for the hypergeometric probability of at least r
votes in the draw with K voters among the N requests. Let
u = floor(m/2). Require k votes per condition in the n sampled
requests. For any integer s from u+k through u+n the error rate
is at most

    H(s,k) + (B−1) H(s+1,s+1−u).

Take the minimum over these s. This handles a data-dependent
choice of level without paying separately for each numerical radius.
The minimum is an operation on design constants. Do it before
the draw, then choose the smallest k making the bound at most
1/20. If none exists, abstain.

**Proof.** Order each column's N rows by how long they keep
voting as the level rises. Break ties deterministically. Thus
every set of voters is a prefix of its own fixed ordering. Let L
be the first level at which a column has at most s voters. Append
one fictitious all-zero level so it exists. Choose one such column A.
All these choices depend on the fixed table, never the draw.

If we report L or above then the first s rows of A include
at least k sampled rows. This event costs H(s,k). Below L, a
missing majority in A also implies that event. Indeed the first
s voters include at most u unmeasured rows, leaving at least
s−u ≥ k sampled ones. For each other column a missing majority
below L means its first s+1 rows include at least s+1−u sampled
ones. Add these B−1 probabilities. Behavioral vetoes only remove
reports or reduce the reported level. This proof needs no
independence between columns.

For B = 1 this gives exactly H(u+k,k), attained by a column of
size u+k. For any B, choosing s = u+n already gives a bound
independent of B. At n = 13 and m = 200 the latter permits
k = 11 for **any** number of conditions. Using
k = 10 can fail even for a single condition as above.

### Why the single-column calculation can fail for a chain

Take n = 24, m = 3, k = 22 and two nested levels. Column A has
25 votes at both levels. Column B has all 27 votes at the first
level and 23 at the second. The sets of two and four nonvoters
are disjoint. Every draw passes the first level. If both A
nonvoters remain, that level lacks a majority (25 choices for
the remaining triple). If at least two B nonvoters remain, the
second level passes and lacks a majority there (142 choices).
These events are disjoint. Error is 167/2925, over 5%, although
a single column costs at most 142/2925. This is a counting
example for monotone columns, separate from the 80-call schedule.

## Planned replay, fixed before computing the new decisions

We know [the original partition audit](split-audit.md), including
the results and sizes, and have computed example thresholds and
the counterexample above. We have not measured coverage under
this new rule. Reuse its five fixed studies, 2,088 opportunities
in total. Use all standard releases, paths and dense native
proposals with the same pilot, versions, request counts, output
vetoes and guards. The new comparison is exploratory.

1. For the complete rule at nominal values, count **all**
   partitions of the pooled matched rows of each proposal. Compare
   the original binomial cutoff, a union bound over B single
   columns, the B-independent bound s = u+n and the optimized
   bound. Reconstruct each case with the same independent
   partition counter as in the audit. Check exact agreement
   with the stored original counts. Separate disagreement due
   only to a missed validity veto. The original column is an
   operating point with a different target.
2. Report expected proposals passing with and without support
   on the remaining requests. No claim of independence across
   releases. Compare cutoffs at each design and number of
   boundary conditions, without tuning their values on the data.
3. On the original split report the full selected radius,
   including abstention and anchor-only fallback. Count actions
   supported on that complement at the reported level. Do not
   treat chronological splits as random. Check the theoretical
   bound by exhaustive enumeration on small monotone tables.
   A lower k for any competing rule must be evaluated on its
   own terms. No changes to previous experimental outcomes.


## Results at the original sample sizes

[0157a74](https://github.com/wtnlwtnl/kernsight-repair/commit/0157a74)
fixed the comparisons. The recomputation matched the earlier integer
partition counts in every case. Of 2,088 opportunities, 933 yielded
a pilot proposal. All required actions were valid on these pooled
tables. No conflict was due solely to a missed veto. The quantities
below are expected counts under uniform partitions. Each table makes
one contribution to each method even if its number of possible
partitions is much larger than that of another table.

|Method|Discovery|Repeat|One call|Sakila|Native|Total supported|Unsupported|
|---|---:|---:|---:|---:|---:|---:|---:|
|Original binomial|152.37|182.66|153.11|38.13|50.22|576.50|4.921|
|Union over B|103.10|124.13|97.39|32.60|44.51|401.73|0.453|
|Use s = u+n|88.99|124.39|94.70|27.40|47.67|383.16|0.250|
|Minimize over s|112.27|141.26|112.33|33.68|48.03|447.57|0.594|

For a pair the new k is 12/13 with m = 20, then 11/13 with
64 or 200. For a single edit it is 21/26, 19/26 and 18/26.
An important control is to choose the smaller k of the two
simple bounds **for each design** before sampling. This costs no
extra error. It matches the optimized threshold in all 16 cells
of the [design table](../results/remaining/study.json). Thus these
data alone show no advantage of an interior s over that combination.

|Method on original split|All nominal|Supported nominal|Supported at maximum level|Anchor only|Supported there|
|---|---:|---:|---:|---:|---:|
|Original binomial|591|575|524|97|96|
|Union over B|409|402|387|78|78|
|Use s = u+n|394|390|378|98|97|
|Minimize over s|468|460|439|98|97|

These are realized counts on the existing chronological batches.
The last row has eight nominal disagreements versus an expectation
below one under randomized partitions. It **does not** correct
carryover or distribution shift. The probability claim is conditional
on the sampling design above, for an individual fixed rule. No rate
conditional on the 468 accepted rules is controlled.

## Software

The ordinary CLI is unchanged if both additional arguments are
omitted. Run from the repository root with the package installed.
This small example draws IDs only. It makes no performance claim.

~~~sh
mkdir -p runs
head -n 22 examples/deadlines/blocks.csv > runs/first-three.csv
python -c 'print("request", *range(4,37), sep="\n")' > runs/queue.csv
kernsight deadlines --history examples/deadlines/history.csv \
  --blocks runs/first-three.csv --roster runs/queue.csv --draw runs/draw.json
~~~

Supply the roster of unused request IDs with the three pilot
requests. Record the draw once. Save the entire output and draw
with the inputs. Append only complete matched blocks to the trial,
in the printed request order. For each step repeat the same command,
adding the requested check CSV only after the timing step asks
for it. A changed roster, pilot, alarm history, inconsistent draw
record or reordered prefix fails. The digest catches accidental
changes. It cannot rule out user manipulation, repeated draws or
selection of a favorable roster. Do not redraw on unfavorable results.

~~~sh
python scripts/remaining_study.py --out results/remaining --verify
python -m pytest tests/test_remaining.py tests/test_roster.py tests/test_deadline_review.py
~~~

The counter uses exact integers and rational probabilities.
The tests enumerate all two-column two-level monotone tables
on four rows, with repeated columns covered by the single-column
test, and three distinct columns at three levels on three rows.
They also check the error counterexample, an explicit boundary
enumeration, the monotonicity of the cutoff search and the CLI.

