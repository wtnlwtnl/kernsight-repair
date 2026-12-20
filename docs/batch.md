# What fraction of a batch of proposed repairs can be wrong?

## Scope, chronology and prior work

A per-release chance of any wrong timing decision and the expected
fraction of bad reports among those selected are different quantities.
The [ten-operation study](multi-operation.md) found 8.170 expected true
and 1.422 expected false complete answers for 4,096 equal-count,
two-option contrasts. The ratio of these expectations is informative,
but it is not the expectation of the fraction. An empty selection has
fraction zero. A false timing answer can mean either discarding a
working smaller action or recommending an action that fails a deadline.

We already know the [finite results](multi-operation.md), earlier
[image results](serial-images.md) and the [selectable range audit](order-range.md).
We have examined some individual confirmation and assessment counts.
The second physical [image trial](neutral-images.md) is still running.
We have not evaluated any batch policy on the stored data. We fix
the comparisons below before that analysis. The study is exploratory.

This is an application of selection-adjusted inference, including
[Benjamini and Yekutieli](https://doi.org/10.1198/016214504000001907),
[Wang and Ramdas](https://doi.org/10.1111/rssb.12489) (especially
Propositions 2 and 4 of the [author version](https://arxiv.org/abs/2009.02824))
and [Xu, Wang and Ramdas](https://doi.org/10.1214/24-EJS2253)
(Definition 6 and Theorem 2 of the [author version](https://arxiv.org/abs/2203.12572)).
Self-consistency and step-up correction are established ideas.
The specific problems here are constructing valid evidence for
a whole repair under shared, history-dependent order bits, and
using the discrete vote counts available in very small benchmarks.

A batch has a **fixed** roster of M release trials. Choose one
method for the batch before measurement. Silent, vetoed and
unsuccessful cases stay in M. Each trial may contribute only
one report. A report can cover many deadlines. The error unit is
any false timing claim anywhere in that report. If R reports are
selected and V of these overstate the evidence, require
E[V/max(1,R)] at most 0.05. The expectation includes pilot and
confirmation outcomes. No bound on the realized fraction, on
individual report precision, on the number of alarms or on
behavioral equivalence follows.

## Vote models and release gate

* For iid confirmation, freeze the actions and the sequence of
  nested questions before using fresh observations. The value
  at each level is the minimum vote count over its requirements
  and all earlier ones. Include valid misses and vetoes. A wrong
  report at count k needs at least k votes on a fixed false
  requirement at the first false level conditional on selection.
  With a 1/2 target this has a binomial upper tail. Require iid
  rows within each such confirmation, allowing arbitrary dependence
  within each row and between trials.
* For the serial experiment the population itself can change
  with past assignments. Use the strict majority of **joint**
  successes over both possible orientations at the histories
  actually visited. A joint success requires every hit and
  every smaller-action miss on that row. It suffices for the
  separate assertions. The assignment must stay concealed
  until potential responses are fixed. Reuse the [path count](order-range-proof.md)
  for one fixed radius or the whole menu of 2,001 radii. The
  batch procedure does not issue a stronger opposite-order
  assertion. Never use the binomial tail for a selected margin
  in this model.
* The error target is about issued repairs. For the empirical
  study require a timely alarm using the recorded change time,
  before batch selection. No pilot or response can replace
  an early first alarm. This retrospective deployment check is
  additional information. It suppresses offers, does not set
  the alarm, and never feeds the detector. In use, require a
  deployment record for this filter. Without such a record
  one can still protect timing claims but cannot infer that
  the alert came after the change. The [joint bound](serial.md)
  on an alarm and its subsequent action is a different guarantee.

## Allocating the risk

Let T(k) bound the chance that some false level has at least k
votes after the pilot. Require k above half the horizon n.
Write p(k) = T(k) − T(k+1), with T(n+1) = 0. For each possible
n select a monotone table r(k) of required batch sizes in 1..M
or infinity for refusal. Stronger evidence never requires a
larger batch. Set 1/infinity = 0. The sufficient check per trial is

    sum p(k)/r(k) <= 1/(20 M).

Use exact integer or rational comparisons. A size s is eligible
if at least s trials have some level at which r(k) is at most s.
Choose the largest eligible size R, or zero. At R return the
largest covered level per qualifying trial. This may be any
prespecified sequence of nested queries. Every threshold, horizon
choice and roster size must pass its own check. There is no
independence requirement between trials in this calculation.

Fix the following allocations and controls, with the spread
then filled option as the primary batch rule.

1. Pointwise gives each trial 5% using T. It has no batch control.
2. Bonferroni gives each trial 1/(20 M).
3. Harmonic correction requires T(k) at most
   R/(20 M H_M), where H_M is the Mth harmonic number.
4. Strongest first starts at n and works down. A smaller
   required size spends more risk.
   Fix the **smallest feasible required size** at
   each step given stronger observations and the remaining budget.
5. Spread starts at r(k) = ceil(20 M T(k)), truncated to
   infinity above M. While the check fails, increase by one all
   finite sizes minimizing r(k)/T(k). Replace M+1 by infinity.
   This tracks a common penalty on tail probabilities, skipping
   changes that cannot alter a decision. Then fill any slack by
   reducing required sizes in descending k order, preserving
   monotonicity, the check and all powers of the initial spread.

Also report the results before filling. The fill is deterministic.
No tuning against observed votes or selection of a winning method.
For different n apply the same algorithm separately.

## Fixed comparisons

### Finite population

Use every stored contrast in the four [ten-operation strata](multi-operation.md)
as its own possible trial, a batch of 4,096 in each stratum. Treat the
table as a population, including ties. Preserve the uniform workload
law, three pilot draws, action order and variable confirmation horizon.
Use the frozen boundary proposal, requiring the whole nominal rule.
Integrate over the pilot and use the exact count recursion at every
attainable cutoff. Check against all original ordinary counts.

For operating characteristics draw 200,000 synthetic batches in each
stratum using NumPy PCG64 with seed 711942 plus the stratum index,
zero-based in order of equal counts then equal reference costs,
two then three candidates. Draw independent outcomes across trials
from the exact joint law of truth, n and votes. This independence is
for illustrating yield and checking calibration in this population.
It is not a requirement for the bound. Compare the same batches,
retaining zero returns. Show expected true returns, expected false
returns, probability of silence, fraction of batches with a false
return and expected false fraction. Cross-check the two fixed
cutoff methods by a separate recurrence for the expected fraction.
Give Monte Carlo uncertainty and distinguish it from exact evidence.

### Measured order trials

Use the 120 native mixtures in the prior serial campaign and
the two 120-mixture panels of the repeat, separately. Use the
original binary serial detector on the prior series and each repeat.
Also show the deferred sign detector on each repeat without using
it to select whichever method worked best. Each trial has one
pilot rule. Keep the prior comparison timings and other vetoes.
A missing complete proposal contributes no report. The primary
menu is all radii including zero. The comparison asks only about
zero. Do not substitute the selected full-menu width into the
one-radius calculation.

Count issued, supported on 200 disjoint BSDS500 tests in both
orders at their own endpoint, and supported on 100 DIV2K photos
in both orders with limits scaled per pixel. Recompute the joint
requirement for those diagnostics. Also record retention at
500 basis points and the nominal separate-majority decisions of
the prior procedure. Assessment is later evidence and is never
used to infer the true fraction of false timing claims at earlier
histories. Related settings and already measured interventions
cannot be counted as additional independent defects.

## Follow-up after seeing all Monte Carlo and order results

Several methods never returned a two-candidate repair in any of
200,000 draws. A simulated zero is ambiguous. With M = 4,096 and
n = 16 even a perfect vote costs M/65536 = 0.0625 if a single
report suffices. The Bonferroni table is empty. The filled
table, however, accepts five such reports together. The measured
order panels also showed large differences between allocations.
Keep the original comparison unchanged. Compute deterministic
enclosures of the five operating characteristics under the same
independent-trial illustration for all 24 cells. Use only the
archived integer laws and exact rational bounds. Make no choice
of thresholds from this follow-up. Treat spread and fill as
distinct even when their simulation outputs are identical.


## Results

### Independent draws from the ten-operation law

The [proof and computation](batch-proof.md) cover the selection
rule, its boundary in a homogeneous special case, and a separate
independent illustration. Counts 2 and 3 give operations equal
numbers of calls. Cost 2 and 3 equalize reference costs. The
numbers 2 and 3 are the candidate counts, not sample sizes.
Each row describes one batch of M = 4,096 in expectation.
The inputs are fixed conditional measurements from the
[previous analysis](multi-operation.md). Each slot samples three
pilot jobs and its full confirmation independently and uniformly
with replacement. No additional system was executed here.

Return and silent are complementary probabilities. Wrong means
at least one erroneous return. Share is the mean of the false
fraction including zero for silent batches. Numbers use the
deterministic [intervals](../results/batch/intervals.json)
rounded to four significant digits. Approximate ones include
the two exact unit probabilities of silence under Bonferroni.
All displayed zeros are exact.

| Population | Method | E true | E false | Return | Silent | Wrong | Share |
|---|---|---:|---:|---:|---:|---:|---:|
| Counts 2 | point | 8.17 | 1.422 | ≈1 | 3.978e-06 | 0.7604 | 0.1436 |
| Counts 2 | bonferroni | 0 | 0 | 0 | ≈1 | 0 | 0 |
| Counts 2 | harmonic | 3.11e-31 | 1.509e-32 | 2.717e-32 | ≈1 | 1.216e-32 | 1.258e-33 |
| Counts 2 | strongest | 0.001281 | 9.993e-06 | 0.000643 | 0.9994 | 9.968e-06 | 4.972e-06 |
| Counts 2 | spread | 3.472e-10 | 5.196e-12 | 7.046e-11 | ≈1 | 5.074e-12 | 1.039e-12 |
| Counts 2 | filled | 3.472e-10 | 5.196e-12 | 7.046e-11 | ≈1 | 5.074e-12 | 1.039e-12 |
| Counts 3 | point | 12.9 | 1.171 | ≈1 | 8.045e-11 | 0.6929 | 0.08038 |
| Counts 3 | bonferroni | 1.332 | 0.0001333 | 0.8107 | 0.1893 | 0.0001333 | 6.91e-05 |
| Counts 3 | harmonic | 0.6003 | 2.293e-05 | 0.4663 | 0.5337 | 2.292e-05 | 1.044e-05 |
| Counts 3 | strongest | 1.351 | 0.0001717 | 0.8108 | 0.1892 | 0.0001716 | 7.453e-05 |
| Counts 3 | spread | 1.105 | 0.00011 | 0.5837 | 0.4163 | 0.00011 | 4.579e-05 |
| Counts 3 | filled | 1.105 | 0.00011 | 0.5837 | 0.4163 | 0.00011 | 4.579e-05 |
| Cost 2 | point | 7.894 | 1.664 | ≈1 | 1.904e-05 | 0.812 | 0.1705 |
| Cost 2 | bonferroni | 0 | 0 | 0 | ≈1 | 0 | 0 |
| Cost 2 | harmonic | 6.402e-43 | 1.599e-43 | 6.668e-44 | ≈1 | 6.478e-44 | 1.333e-44 |
| Cost 2 | strongest | 3.085e-05 | 6.575e-07 | 1.574e-05 | ≈1 | 6.531e-07 | 3.285e-07 |
| Cost 2 | spread | 1.308e-14 | 7.993e-16 | 2.775e-15 | ≈1 | 7.34e-16 | 1.598e-16 |
| Cost 2 | filled | 1.308e-14 | 7.993e-16 | 2.775e-15 | ≈1 | 7.34e-16 | 1.598e-16 |
| Cost 3 | point | 4.458 | 0.5223 | 0.9977 | 0.002262 | 0.4092 | 0.09858 |
| Cost 3 | bonferroni | 0.03191 | 5.477e-05 | 0.03154 | 0.9685 | 5.477e-05 | 5.39e-05 |
| Cost 3 | harmonic | 0.005294 | 4.184e-06 | 0.005286 | 0.9947 | 4.184e-06 | 4.173e-06 |
| Cost 3 | strongest | 0.03191 | 5.477e-05 | 0.03154 | 0.9685 | 5.477e-05 | 5.39e-05 |
| Cost 3 | spread | 0.00601 | 5.779e-06 | 0.005585 | 0.9944 | 5.778e-06 | 4.912e-06 |
| Cost 3 | filled | 0.00601 | 5.779e-06 | 0.005585 | 0.9944 | 5.778e-06 | 4.912e-06 |

The ratio 1.422/(8.170+1.422) is about 14.8%. The expected
fraction is 14.36%. The per-trial rule meets its own objective
and misses the batch objective in all four populations. Paying
for the batch can effectively erase all answers. For two
candidates even 16 successes cost 4,096/65,536 = 0.0625 if
one return is enough. Among these tables no protected procedure
can offer that. With filled, five perfect results suffice, but
their expected count in Counts 2 is only 0.0446. The probability
of **any** return is below one in ten billion. For three
candidates the 26-draw singletons have more resolution. The
strongest-first allocation slightly exceeds Bonferroni in
Counts 3. The prespecified filled allocation recovers more
answers than harmonic but fewer than Bonferroni. Filling the
spare budget has little practical effect here.

The stored [200,000 draws per population](../results/batch/study.json)
reproduce these rates within the declared simulation checks.
Full per-mean standard errors are in that file. Across the
72 proportions a simultaneous 95% Hoeffding half-width is
0.00447. A zero simulation count can mask a small positive
probability, as it did for both filled two-candidate panels.
A separate floating-point Poisson-binomial check agrees on
all ten fixed-cutoff quantities per population.

### Reusing measured votes under a different error objective

Each panel keeps 120 roster slots. Previous is the earlier serial
experiment. Full and mixed are the repeat's monitoring loads.
Binary and revised use the two corresponding alarm rules. Timely
counts were 115, 117, 117, 24 and 109 in the order of the table
below. There were 72, 71, 71, 15 and 71 proposals offering
complete confirmation data. The original procedure with separate
requirements at the nominal limit issued 49, 58, 58, 12 and 55
policies. It additionally protected early alarms.

Zero asks only for the nominal **joint** assertion. Grid offers
2,001 radii using the joint assertion even at zero. Positive
means a radius above zero. Five counts reports covering 500 bp.
B@5 checks that smaller width, B and D check each report's own
endpoint on BSDS500 (200) and scaled DIV2K (100). Both means
successful on both data sets. No measures are pooled over
orders. Each order must pass its own majority.

| Panel | Method | Zero | B | Both | Grid | Positive | Five | B@5 | B | D | Both |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| previous | point | 49 | 48 | 41 | 43 | 43 | 36 | 36 | 40 | 32 | 31 |
| previous | bonferroni | 37 | 37 | 36 | 31 | 31 | 29 | 29 | 31 | 28 | 28 |
| previous | harmonic | 43 | 43 | 39 | 35 | 35 | 31 | 31 | 34 | 30 | 30 |
| previous | strongest | 43 | 43 | 39 | 41 | 41 | 35 | 35 | 39 | 31 | 31 |
| previous | spread | 44 | 44 | 40 | 43 | 43 | 36 | 36 | 40 | 32 | 31 |
| previous | filled | 44 | 44 | 40 | 43 | 43 | 36 | 36 | 40 | 32 | 31 |
| full/binary | point | 59 | 58 | 55 | 51 | 51 | 47 | 45 | 49 | 46 | 45 |
| full/binary | bonferroni | 40 | 39 | 38 | 37 | 37 | 32 | 31 | 36 | 34 | 34 |
| full/binary | harmonic | 51 | 50 | 49 | 37 | 37 | 34 | 33 | 36 | 34 | 34 |
| full/binary | strongest | 51 | 50 | 49 | 48 | 48 | 44 | 42 | 46 | 45 | 44 |
| full/binary | spread | 53 | 52 | 49 | 51 | 50 | 47 | 45 | 49 | 46 | 45 |
| full/binary | filled | 53 | 52 | 49 | 51 | 50 | 47 | 45 | 49 | 46 | 45 |
| full/revised | point | 59 | 58 | 55 | 51 | 51 | 47 | 45 | 49 | 46 | 45 |
| full/revised | bonferroni | 40 | 39 | 38 | 37 | 37 | 32 | 31 | 36 | 34 | 34 |
| full/revised | harmonic | 51 | 50 | 49 | 37 | 37 | 34 | 33 | 36 | 34 | 34 |
| full/revised | strongest | 51 | 50 | 49 | 48 | 48 | 44 | 42 | 46 | 45 | 44 |
| full/revised | spread | 53 | 52 | 49 | 51 | 50 | 47 | 45 | 49 | 46 | 45 |
| full/revised | filled | 53 | 52 | 49 | 51 | 50 | 47 | 45 | 49 | 46 | 45 |
| mixed/binary | point | 12 | 11 | 9 | 10 | 10 | 7 | 7 | 7 | 6 | 5 |
| mixed/binary | bonferroni | 8 | 7 | 7 | 8 | 8 | 6 | 6 | 6 | 8 | 6 |
| mixed/binary | harmonic | 8 | 7 | 7 | 8 | 8 | 6 | 6 | 6 | 8 | 6 |
| mixed/binary | strongest | 10 | 9 | 9 | 8 | 8 | 6 | 6 | 6 | 8 | 6 |
| mixed/binary | spread | 8 | 7 | 7 | 8 | 8 | 6 | 6 | 6 | 8 | 6 |
| mixed/binary | filled | 8 | 7 | 7 | 8 | 8 | 6 | 6 | 6 | 8 | 6 |
| mixed/revised | point | 57 | 55 | 52 | 52 | 52 | 46 | 45 | 48 | 42 | 41 |
| mixed/revised | bonferroni | 45 | 43 | 43 | 41 | 41 | 34 | 33 | 38 | 39 | 37 |
| mixed/revised | harmonic | 52 | 50 | 49 | 44 | 44 | 38 | 37 | 41 | 42 | 40 |
| mixed/revised | strongest | 52 | 50 | 49 | 49 | 49 | 43 | 42 | 46 | 41 | 40 |
| mixed/revised | spread | 53 | 51 | 50 | 50 | 50 | 45 | 44 | 47 | 42 | 41 |
| mixed/revised | filled | 53 | 51 | 50 | 50 | 50 | 45 | 44 | 47 | 42 | 41 |

In the previous campaign the filled grid offered 43 ranges
against 31 Bonferroni and 35 harmonic. At their own endpoints
40, 31 and 34, respectively, held on BSDS500. Restricting
the filled procedure to zero instead yielded 44 supported
nominal decisions. In the new mixed-size runs, the same
allocation yielded 6 supported endpoints for the binary alarm
and 47 for the revised one. At the endpoints the held fractions
sometimes **decrease** as more reports are issued. Spread and
filled made identical individual decisions in all ten order
comparisons. The differences from harmonic cannot be attributed
to the final fill.

These are exploratory reanalyses of two campaigns. There is no
separate guarantee for every method at once. The narrower
question at a fixed radius must be specified ahead of time.
Rechecking at a radius smaller than the claimed endpoint is
a diagnostic within the covered range. A failure or success
on future inputs is not the hidden truth at the measured
confirmation histories. Neither empirical transfer rates nor
these reruns validate the concealed-order assumptions.

## Reproduce

[Exact mass file](../results/batch/laws.json.gz),
[verified order results](../results/batch/images.json) and
[tests of the counting recurrence](../tests/test_batch_intervals.py)
accompany the code. From a checkout with analysis dependencies
run the following offline.

~~~sh
python -m pytest tests/test_batch.py tests/test_batch_intervals.py
python scripts/batch_law.py --out results/batch --results results --verify
python scripts/batch_study.py --out results/batch --verify
python scripts/batch_intervals.py --out results/batch --verify
python scripts/batch_images.py --results results --out results/batch --verify
~~~

The two trial modes correspond to different evidence and
questions. For numerical requirements without intervention
data these routines cannot supply reports.

