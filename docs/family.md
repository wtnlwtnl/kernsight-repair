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
