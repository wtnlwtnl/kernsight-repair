# Can a simultaneous test replace the pilot?

This comparison follows the two configuration collections, the historical
Brotli tables and the design of the live native trial. Timing of mixed and
Brotli releases is underway. We have seen their progress counters and
wall costs, without computing the decisions. The linked pipeline study
has not started. This is a stronger statistical control, additional to
[search order](search.md) and [action sizing](grades.md).

## Question

A single pilot can choose the wrong set. Under the same observation cap
one could assess **all** candidates, then take the first qualifying action.
Comparing only an uncorrected variant of this rule would give the pilot
an advantage in error control. Instead compare simultaneous testing
under the same 0.05 per-trigger budget for an overstated claim.

Use the same frozen candidate order, target, guards and alarm. With d=2
there are three nonempty actions. With d=3 take six singletons or pairs.
At each of n distinct requests, observe the full family and the control.
For each set evaluate the three nested levels with a single threshold.
Use a per-action budget of 0.05 divided by the family size. As in the
[original proof](grades.md), overstatement at any one action requires
the first false level to pass. By the union bound, overstatement for
any action, hence for any reported one, has probability at most 0.05
under the same assumptions, regardless of dependence between actions.
Every candidate must preserve output on all its measured requests.
Take the first action reaching level two or three. Apply the independent
behavior veto if specified. Never fall back on a veto. Do not make
positive statements about unselected actions.

Select n and k before analysis by the same binomial power calculation
at 0.8 for one binding condition. Scanning all horizons that fit 80
executions gives the following settings. Also include a matched-only
and a pass-only alternative for each simultaneous test. Their cutoffs
apply to the corresponding single claim. The pass-only method may
accept on restoration even with smaller feasible subsets.

|Changes|Arms including control|Threshold k / n|Cost|Marginal power at 0.8|
|---|---:|---:|---:|---:|
|2|4|14 / 18|72|0.71635|
|3|7|10 / 11|77|0.32212|

As a diagnostic, remove the correction and optimize the horizon under
per-action error 0.05. This method has **no** 0.05 family guarantee.
For illustration, take independent fair target indicators on every
action on each fresh request, with all outputs valid. No action has
strict majority support. The chance a pass-only method accepts any
action is one minus the product of all rejection probabilities. The
probability the nested method accepts is at least the same quantity
restricted to the singletons. This constructed example is a statistical
check, separate from any project.

## Schedule and outcomes

Use both contracts on mixed releases, the original linked job endpoint,
and the composite joint size and time endpoint on the **dense** Brotli
replica. Use the earliest n eligible requests from the first screen,
then the next screen if available, then confirmation on the two Python
studies. On the dense replica take the first n of the 29 shadow blocks,
including the three otherwise used as a pilot. These experiments have
no initial pilot cost. Include missed detections in all denominators.
Use exactly the 20 untouched requests and existing functional guards for
each of the earlier studies. Compare with the corresponding size-based
nested policy, matched-only and pass-only policies, and require the
decisions to equal their existing archives. Do not compare a live
decision to a shadow policy as if measured on the same requests.

Report on each primary stratum, controls and stress cases. Retain
per-change or per-application omission checks, per-version omission
for the native trial and paired counts. Give strict minimality, excess
scope, failure to attain the target, output loss and costs separately.
Also calculate how often simultaneous confirmation recovers a minimal
action where the split pilot had no nominee, or nominated something
else. Scope here refers to the empirical held reference.

For the existing external workload populations an additional comparison
can compute probabilities by integrating over all uniformly drawn ballots
under both designs. It is exploratory. Results from either finite model
should not be mixed with measured durations on this host.

## External calculation

For each fixed workload mix, encode each elementary condition by a set
of workload IDs where it succeeds. A candidate passes if each required
condition reaches k successes among n draws. To count when a candidate
is first, take the intersection of its conditions and use inclusion and
exclusion to subtract earlier candidates. Skip inconsistent intersections
where two disjoint sets of workload IDs would both require a majority.
Delete a redundant condition if its success set contains another required
set. Include the same-request condition as an additional constraint to
count the strongest level among selections. Compare each result with
the full finite population. All numerators are counts of ordered samples
and the denominator is the number of named workloads raised to n.

To count an intersection of u remaining conditions, make a histogram
of the failure vectors across workloads. Let c be the count for zero
failures. For j draws with at least one failure each, accumulate a tuple
of u failure counts, retaining only tuples whose largest component is
at most n−k. Extend each state by each nonzero vector, multiplying by
its frequency. No valid tuple contains more than u(n−k) nonzero draws.
Multiply each surviving j-step total by the number of choices of j
positions and by c raised to n−j. Sum from zero to min(n, u(n−k)).
The [implementation](../kernsight/family_exact.py) preserves all
within-request correlations. [Tests](../tests/test_simultaneous.py)
include independent enumeration and 2,410 small workload histograms.

[First collection](../results/workloads/family.json) and
[second collection](../results/landscape/family.json). Each entry gives
the percentage of orientations with an available singleton or pair
where the returned set qualifies and has no qualifying strict subset.
The first row averages per system equally among those with opportunities.
The comparison is descriptive and conditions on the same population
for both methods. The two additional rows check the SQLite direction
and Apache data exclusion.

|Population|2 simultaneous|2 split|3 simultaneous|3 split|
|---|---:|---:|---:|---:|
|ICSE 2023 macro|46.19|45.58|36.33|49.16|
|LLVM|14.75|14.48|4.72|14.85|
|SQLite|12.16|10.80|3.80|10.03|
|Apache|16.05|15.47|4.63|13.29|
|SQLite reversed|9.37|8.71|2.97|8.86|
|Apache seven|15.81|15.13|5.70|14.26|

The direction reverses between two and three switches. With two, the
simultaneous test can reach every candidate on 18 requests, avoiding a
poor nomination at the cost of measuring all four arms. With three, each
of six hypotheses gets only 11 draws and needs 10 successes. The split
strategy loses most opportunities on the second collection even though it
retains more than the simultaneous control on cubes. The split design also
allows more excess than simultaneous testing on these cubes. For example,
the first collection gives 0.00590% versus 0.00085% excess at d=3. The
maximum calculated overstatement probability for a corrected simultaneous
nested decision is 0.02247 in the first collection and 0.03083 in the
second, including sensitivity views.

### Measured mixed release outcomes

In [the paired results](../results/mixed/family.json), 141 of 336 main
cases meet the per-component target minimally under both nested designs.
The split rule adds 46, and misses four recovered by the simultaneous
rule. Those four splits nominated the same action but could not confirm
it. Across the eight omissions, removing all triples containing one
historical edit leaves a net difference of 23 to 30 among the remaining
210 cases. For the job-only contract, 209 are shared, 25 unique to split
and one unique to simultaneous, for 234 and 210 minimal outcomes.
These are descriptive application-level results under shared timings.

On the independent fair null, the uncorrected per-action choice at
d=3 is 9 of 11. The chance of selecting at least one passing action
is 18.09%. Even requiring subset checks gives a lower bound of 9.50%
from the three singletons. The corresponding corrected probabilities
are 3.46% and a lower bound of 1.75%.
