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

