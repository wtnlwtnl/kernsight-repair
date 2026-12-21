# How much would any smaller set of flags lose?

Exploratory analysis plan, 21 December 2026 UTC. We know the full
archive and the results of the cycle, magnitude, centered step and
[segmentation](SEGMENTATION.md) analyses. The latter full-history
restriction left seven panels and none had a gain. A single retained
flag makes a gain impossible. Even where several remain, there are
fewer opportunities to observe one. Before calculating the comparisons
below, specify a reference that matches the smaller set sizes.

## Counterfactual selection

Use the 73 original complete instruction panels. For each rollup and
rule take the **actual number** k of retained flags. For comparison,
choose k flags uniformly without replacement out of its original d,
independently across panels. Count panels with any coverage gain.
Integrate exactly over these choices and give an equal-tailed 95%
range of possible totals under random retention. Repeat holding the
number of flags with any member match fixed as well, then holding
counts within benchmark, and separately within benchmark and scenario.
Use each rule's member definition for the stratification by match.
Report the number of rollups for which choices can affect the count,
including when every choice is forced.

The comparisons use the following restrictions on whole merges.

* At least 0.1%, 0.2% or 0.5% higher instruction count.
* Strict increase in cycles, or a flagged increase in cycles.
* Both centered five-per-side fits put an upward split at W.
* Joint upward cut by binary segmentation and PELT on full histories
  or each of the four short windows in Fig. 6c. For short histories
  also repeat on the common support that allows all lengths.

Leave the member definition unchanged in all comparisons, including
the cycle ones. Additionally apply the corresponding magnitude and
cycle requirements to members on **every** eligible flag and repeat.
For these last results a stricter definition can remove some matches
from a member and thereby create a new gain. Count it if it happens.
When k is zero record zero contribution. Include the possibility that
no member matches. A partial cohort is not substituted for the 73.

## Computation and limits

A subset has no gain exactly when some member matches every selected
key that has any match. Include keys without matches in the allowed
set for every member. Count the union of these events with exact
integers by inclusion and exclusion over intersections. Multiply
binomial coefficients across strata. Check explicit enumeration on
small panels and cross-check against the independent count-vector
recursion used for [matching controls](BALANCE.md) on tractable cases.

Uniform subsampling is a descriptive reference. Adjacent configurations
can share code and noise, so exchangeability would be a strong assumption.
Neither confidence intervals for Rust nor tests of algorithm quality
follow from these ranges. The question is whether retaining equally
many flags in each observed rollup already predicts a comparable loss.
