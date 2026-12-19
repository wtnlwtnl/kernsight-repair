# What does a timing experiment actually establish?

This is an additional analysis, fixed after the
[finite-population results](workloads.md) and the first Django follow-up.
Those observations motivate it. We have seen the progress counter on
the mixed-job experiment and some timing and setup output for separate
case studies. We have not calculated the mixed-job comparisons or run
the interacting pipelines. The earlier designs and figures of merit
remain in force. This analysis does not redefine success after a negative
result.

## Three nested statements

Use one fixed alarm and one nominated set S. On each subsequent matched
request let H denote a valid target hit by S. For each nonempty strict
subset T let F(T) denote a valid target **miss** by T. A missing or
incompatible arm cannot establish F. The following are different claims
about a fixed population of such requests.

1. **Restoration**. H occurs with probability greater than one half.
2. **Minimality**. Restoration holds and every F(T) occurs with
   probability greater than one half. This is sufficient for
   inclusion-minimality with respect to majority attainment. It requires
   positive evidence against every smaller change. An exact tie on a
   subset leaves the population condition unestablished.
3. **Matched necessity**. The conjunction of H and every F(T) occurs
   with probability greater than one half on a single matched request.

For a singleton all three claims are identical. For a larger set the
third implies the second, which implies the first. A high restoration
rate may coexist with unnecessary changes. Conversely a majority for
each individual condition need not imply a majority for their conjunction.
Our [external table](workloads.md) has many instances of this latter
difference. We want to preserve evidence for weaker conclusions without
silently upgrading them. A statement about S says nothing about an
unrelated alternative.

Nominate once on the three-block pilot, with the separate condition and
existing ranking. This prioritizes a singleton with two hits, then a pair
with two hits and two valid misses of each singleton separately. Require
the nominee's output to be valid throughout the pilot. If every result
is valid this nominates exactly as the pass-only pilot. Any majority
singleton would have preceded a pair. Otherwise both singletons already
have two misses whenever a pair is considered.

### One error budget for the strongest claim

In the chosen confirmation horizon n set a threshold k with
Pr[Binomial(n, 1/2) ≥ k] ≤ 0.05. Require at least k observations of H,
then of each F(T) separately, then of their conjunction, for levels 1,
2 and 3 respectively. Output loss by S vetoes the proposal. Return the
highest level attained. Treat level 1 alone as evidence for review.
Keep an action only at level 2 or higher and subject to any independent
behavior veto. Also report the result under a level 3 requirement.

Condition on the entire pilot history and use only fresh blocks. For a
fixed population the false statements form a suffix. Overstatement
requires passing its first member. If it is level 1 or 3, a single
event has probability at most one half. If it is level 2, at least one
of its necessary marginal conditions has probability at most one half.
Passing all conditions requires passing that one. In each case the event
of overstating **any** level is contained in reaching k on that condition.
This is an intersection-union test inside a fixed sequence of claims.
It does not require independence of the arms. This argument controls
overstatement per trigger, conditional on a single pilot result, even
though the reported level itself is chosen from confirmation data.

For iid blocks, the binomial expression bounds that probability. The same
count bound holds if, given each history, the same implicated condition
has conditional probability at most one half on every new block. Backward
induction bounds the chance of reaching k from r current successes by the
fair-coin tail for k-r successes in the remaining blocks. The bound is
monotone in r, hence at each step the largest allowed conditional success
probability gives the largest bound. This argument does not extend the
population interpretation to arbitrary drift or changing null conditions.
The validity check and a post hoc veto can only reduce overstatement.
There is no correction for reusing an alarm, choosing a different action
after confirmation or published analyses selected after exploring data.

## Spending a fixed number of executions

Use the original cap of 80. The pilot costs 21 executions for three
suspected switches or 12 for two. Replaying all subsets of a set S costs
2 raised to its size per block. Select the confirmation horizon before
any confirmation draws. For all integer n that fit both the remaining
budget and the number of available fresh blocks, choose the smallest
threshold k satisfying the bound above. Choose n maximizing binomial
power at the original 0.8 design point, breaking ties by shorter horizon.
The design point is a preference, not a fitted rate. Optimize against
one binding condition, with no assertion of optimality for composite
hypotheses or mixed workloads.

|Candidates / fresh cap|Singleton n, k|Pair n, k|Maximum total for singleton / pair|
|---|---|---|---|
|Two / 17|16, 12|16, 12|44 / 76|
|Three / 26|26, 18|13, 10|73 / 73|

A fixed-horizon comparison uses 13 and 10 for all nominations. In a
pass-only comparison, make the additional budget available to the
baseline too. It needs just the control and the nominee. The hypothesis
for that comparison concerns only restoration.

### Exact pruning

With r blocks remaining a condition is settled if its count is at least
k or its count plus r is below k. Stop the entire trial on an invalid
nominee or once restoration is impossible. Continue comparing S and
the current program through n in every other case. This protects the
whole chosen-arm output panel. Stop measuring **all smaller arms** when
the following holds after a completed block.

- The conjunction is settled.
- The collection of smaller conditions is settled, either because every
  one reached k or because some condition is impossible.

No possible completion can change either statement. Before that point
every new block still checks all proper subsets. Do not change a decision
within a block, where measurement order can be correlated with the
outcome. Validate against an independent dense count and report required
executions. The replay estimates information requirements. Measuring
fewer arms on a machine can change the timings themselves.

## Checks and workloads

On mixed releases and linked applications keep the original combined
monitor, projected ranking, contract and guard. Use the original pilot
of three. For 13 confirmation blocks take the last three first-batch
blocks and the ten audit blocks. For 16 take the last six and ten.
For 26 add the full middle batch, preserving chronological order.
Use these samples for every method at a given horizon. Never use any
of the 20 assessment requests in selection, horizon choice or confirmation.
Report the original split and split-separate methods and add scope-sized
confirmation for joint only, pass only and the full hierarchy. Compare
levels 2 and 3 at each horizon. Summarize all primary, control and stress
cases. Report vetoes, exact and minimal decisions, excess, late, invalid
and unresolved cases, execution counts, paired disagreements, and
sensitivity to removing one workload family or change.

For independent evaluation on held requests, retain the original majority
and minimality metrics. Additionally check positive evidence against
every smaller arm at level 2 and majority joint support at level 3.
Count how often the reported timing level exceeds the strongest level
supported by the empirical assessment. Exclude behavior-vetoed decisions
from this particular count and expose their number separately. A timing
claim may generalize poorly without making the original count erroneous.
Twenty observations cannot reliably identify a probability close to
one half.

For the external configuration table use the same fresh caps for d=2
and d=3. This extension is exploratory. Use exact uniform workload
probabilities and the original column order. Integrate over all pilots.
For each nominee compute the probability of each level from the three
nested test probabilities, preserving dependence in the separate rule.
The full information cost is a ceiling. Report overstatement separately
from excess scope and repeat the equal-system macro summaries. Verify
the overstatement bound for every orientation. No output guarantees are
attached to those tables.


## External results

[Exact calculations for all complete squares and cubes](../results/workloads/grades.json),
under the same [data terms](../results/workloads/README.md). The table
averages over systems with at least one eligible timing opportunity,
conditioning within each system on that opportunity. There are eight such
systems for squares and five for cubes. Each rate is a percentage.
Planned executions are expected upper costs before pruning, including
the possibility of no nominee.

|d|Rule|Minimal|Excess|Late|Average planned executions|
|---|---|---:|---:|---:|---:|
|2|Fixed, nested claims|44.356|0.00173|0.295|37.30|
|2|Sized, nested claims|45.584|0.00124|0.237|43.14|
|2|Sized, matched only|45.245|0.00058|0.237|39.83|
|2|Sized, pass only|48.484|0.73414|0.240|38.58|
|3|Fixed, nested claims|45.144|0.00590|0.344|46.47|
|3|Sized, nested claims|49.165|0.00590|0.254|64.27|
|3|Sized, matched only|48.716|0.00122|0.254|60.95|
|3|Sized, pass only|51.591|0.70042|0.267|64.27|

On cubes the 4.02 point gain of the sized over fixed policy is due to
additional singleton observations. The pair horizon and pilot are
identical. Allow a restoration-only claim and use all available paired draws. The expected proportion
of minimal outcomes increases again. This also admits more excessive
actions. Whether that trade is desirable depends on what it costs to
lose a useful change. Under the nested rule and size-dependent design,
2.10% of the same cube comparisons receive evidence of restoration
alone and 0.43% meet the marginal conditions without reaching matched
necessity. The corresponding rates on squares are 3.64% and 0.32%.

Across all orientations of both dimensions the largest computed chance
of overstating a nested claim in either horizon design was 0.03461.
This calculation checks the sampling law on these finite tables.
It is not an estimate of a bound on a live system.

The external script reconstructs each original fixed decision rate and
requires equality to the earlier separate, joint and pass estimates.
The testing code compares the dynamic program to independent enumeration
and checks dense versus pruned decisions on 1,500 generated sequences.
