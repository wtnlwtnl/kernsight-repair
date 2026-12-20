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
