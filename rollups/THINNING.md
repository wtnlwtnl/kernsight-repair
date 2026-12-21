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
## Observed and reference counts

Each number counts panels with any additional match among the same 73.
The first table holds the original member flag rule fixed. Short cuts use
common support across lengths. Brackets are 2.5th and 97.5th percentiles
of the count under random selection. The last column gives the number of
panels whose gain indicator can still change under benchmark quotas.

| Whole-merge requirement | Actual | Same size | Same size per benchmark | Variable |
|---|---:|---:|---:|---:|
| 0.5% increase | 8 | 13.05 [11, 15] | 7.55 [7, 9] | 3 |
| Cycle flag | 1 | 2.29 [1, 4] | 1.66 [1, 2] | 2 |
| Centered step | 23 | 26.79 [24, 29] | 22.84 [21, 24] | 4 |
| Both cuts, 3 from W | 12 | 19.90 [16, 23] | 12.92 [11, 15] | 6 |
| Both cuts, 5 from W | 12 | 19.87 [17, 23] | 13.04 [11, 15] | 6 |
| Both cuts, 10 from W | 12 | 19.45 [16, 22] | 12.69 [11, 15] | 7 |
| Both cuts, 20 from W | 13 | 19.21 [16, 22] | 13.50 [11, 15] | 7 |
| Both cuts, full history | 0 | 1.21 [0, 3] | 0 [0, 0] | 0 |

At five observations from W, 40 panels still have two flags, and 39
have two with a match. Even conditioning on the number with matches
leaves an expectation of 20.60. Conditioning on benchmark instead
changes the question considerably. In 67 of the 73 rollups the retained
numbers by benchmark alone rule the gain in or out. This limits the
interpretation of agreement with the benchmark-stratified reference.
The zeros for the full fit give little information about the value of
the second member on a more diverse target.

Changing both the whole and member rules gives different answers.
At 0.5% on both, the observed count is 7 and the same-size random mean
is 5.78. Requiring both counters to flag on both comparisons gives 0,
with a random mean around 0.001 for the size-only reference. The value
is so small because few member entries pass both tests even across the
full 1,270 keys. This comparison never assigns a filtered-out match
on the member side to a new key.

## Reproduction and reading the tables

After `score.py`, `history.py`, `segmentation.py` and `cycles.py`,
run `python -S src/thinning.py`. The [rollup table](results/thinning.csv)
records the positive and total counts of equally likely selections,
including one empty selection if no flag survives. [Summaries](results/thinning_summary.csv)
convolve the corresponding Bernoulli probabilities, using exact rational
arithmetic until export. `size` preserves the total per rollup, `matched`
also preserves how many have any match, `benchmark` instead fixes each
benchmark's count, and `scenario` uses the pair (benchmark, scenario).
`common` restricts sampling to flags observed at all five short lengths.
`original` preserves the member rule. `strict` applies the matching
restriction to members too. Unit checks compare every 3-by-3 mask table
at four sampling patterns with explicit enumeration, plus 100 seeded
larger examples against the count-vector method.
