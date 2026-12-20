# Are the two measurement periods interchangeable?

This is a **retrospective model check**, separate from the original
comparisons. We know their headline results, including unsupported
actions. We have also seen the [redraw analysis](redraw.md), including
the small probabilities of unsupported actions under a particular
hypothetical population. The actual confirmations did not sample
from the fixed later measurements. Here we ask a different question.
Could the short and long measurement batches be treated as a random
partition of the same rows? This matters for the usual assumption
of representative, identically distributed fresh requests. It
cannot establish it.

## Fixed choices before running this analysis

Check all 336 historical mixed deployments separately in Discovery,
Repeat and One call, the 960 unshifted Sakila changes and the 120
mixed releases in the second native study. Include cases without
an alarm or proposal in the ledger. Only a fixed proposal has
rows to test. Use the original ranking, pilot and joint mapping
for every deadline subset. For Sakila, use the stage-aware policy
on the all-variant **dense** table of that experiment. Keep distinct
the separate, job-first choices that the scheduling study revisits.
Use the dense period with **only the required** variants on the
native tasks. Do not pool measurements of unrun cells or selections
made by other methods.

Use complete nominal decisions. On all five panels define a conflict
as confirming a complete rule on the short batch but not attaining a
strict majority for every obligation plus all output checks on the
long one. Keep exact ties as failures. Also record the opposite
disagreement and both-pass count. These are indicators on measured
rows. A conflict need not represent rejection of a true population
hypothesis, violation of a statistical guarantee or evidence that a
repair is unsafe. Do not change any return, cutoff or behavior check.

## A conditional model and a finite diagnostic

Condition on everything needed to freeze this deployment's decision
before confirmation and on the pooled multiset of n + N measured
rows. The diagnostic null says the short batch has the law of a
uniform n-subset of those labeled rows, leaving the other N for
assessment. The original n is 13 for a pair or 26 for a singleton.
The original N is 20, 64 or 200. Use the same n draw for every
condition of a rule. This model concerns **vote rows**, ignoring raw
input identity. Inputs are paired across versions. Their order can
be ignored for this verdict because all required cells were measured.
The model would follow from conditional exchangeability of those
rows. Randomizing version order within a row, by itself, provides
no such guarantee.

For each proposed rule calculate the exact counts of subsets
leading to each of the four outcomes. A one-sided diagnostic for
the event above takes value p = Pr(conflict) on a conflict, 1
otherwise. For fixed populations this is a super-uniform p-value
under the model. Correct over the entire fixed list of
336 + 336 + 336 + 960 + 120 = 2,088 opportunities by Holm's
procedure at 5%, with p = 1 for a nonproposal. This deliberately
includes missed alarms. Multiplicity adjustment within this
diagnostic cannot undo exploratory selection of the question.

Report exact expected numbers under the model by summing the
probabilities. For an observed positive conflict count t, also
report min(1, expected / t) as Markov's bound on the upper tail
under the joint null. These calculations require no independence
between deployments. Use no binomial test on the number of
deployments. Check decisions on the actual partition against
archived outcomes, all marginals against the separate subset
count and small synthetic tables by exhaustive enumeration.
Examine where a conflict comes from and keep failures of the model.
A distributional difference can reflect timing drift, contention,
the benchmark setup, the earlier selection of a pilot, genuinely
different inputs or other sources. For example the native study
used training photos for confirmation and different test photos
in a later period. This audit cannot separate those explanations.

## How to count every partition

Write F for the rows that cannot supply a particular required
vote. On the short n rows choose at most n − k members of F.
If the remaining rows also need h votes, at most |Fᶜ| − h
members of Fᶜ can go in the short batch. Impose both constraints
for each column. If a standing guard fails or a vetoed row exists,
both batches cannot pass together. A failure column contained in
another is redundant on both sides. The [multiplicity recursion](redraw.md)
accepts different budgets on different columns. Subtract the both
count from each separate marginal to find the two disagreements.
Check that counts are nonnegative and sum to C(n+N,n).

## Results

Columns one and two are the **numbers of releases**, with Both
denoting a confirmation and a supporting assessment. A conflict
has a positive confirmation only. Expected conflicts refer to the
conditional model. Tail bounds use Markov's inequality.

|Study|Releases|Both|Conflict|Assessment only|Neither after selection|No proposal|Expected conflicts|Tail bound|
|---|---:|---:|---:|---:|---:|---:|---:|---:|
|Discovery|336|156|3|31|48|98|0.932|0.311|
|Repeat|336|179|4|48|34|71|1.777|0.444|
|One call|336|152|3|39|47|95|1.630|0.543|
|Sakila|960|37|2|26|59|836|0.497|0.249|
|Native, dense required arms|120|51|4|6|4|55|0.085|0.021|
|Combined|2088|575|16|150|192|1155|4.921|0.308|

Across all studies, 16 conflicts versus 4.92 expected is insufficient
to reject by this conservative aggregate bound. The native-only
bound is a descriptive subgroup result. One opportunity, image
pipeline 27, passed the per-opportunity diagnostic threshold after
the family correction. The next smallest raw probability, for
image pipeline 124, was 0.000225 (adjusted 0.470). Retain the full
[ledger](../results/split) rather than selecting those cases alone.

For case 27 the linked stages are color lookup, box blur and reduction.
The proposal always restores blur. All output checks passed. The
all-stage vote implies every other singleton success vote and is
therefore the only one needed. It passed **26 of 26** confirmation
rows and **98 of 200** assessment rows, with a blur limit of 1.8531 ms.
The pooled table has 124 votes. To face a failed assessment (at most
100 votes) and a passing confirmation (at least 18), the short
batch must contain at least 24 votes. The exact probability is

    sum from x=24 to 26 of C(124,x) C(102,26−x) / C(226,26)
        = 0.00001620281607

Holm's adjustment gives 0.0338315. In successive groups of 20
assessment inputs the median blur times under that repair were
1.380, 1.534, 1.958, 1.968, 1.959, 1.950, 1.310, 1.371, 1.303
and 1.439 ms. Each group used different photographs. This is a
reason to scrutinize the sampling assumption. It is neither a
causal explanation of the original run nor a universal estimate of
miscalibration. We have made many exploratory comparisons elsewhere.

~~~sh
python scripts/split_study.py --out results/split --verify
python -m pytest tests/test_redraw.py
~~~
