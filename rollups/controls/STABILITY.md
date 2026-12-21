# How much can the least number of edits change?

21 December 2026 UTC. Exploratory addition to [the decision
rules](../DECISIONS.md), after 23 of 30 builds of #165760, partial
CI measurements (including variable `tt-muncher` runs) and input checks.
The three four-member studies and the new forward edit have yet to
start measurement. Keep both the original median rule and its
conservative counterpart, even where they disagree.

## What the question means

One scalar per measured version and input can take any value in the
closed interval between the minimum and maximum of that triple.
The same version on the same input has a **single** value wherever
it occurs, including as the reference. Different inputs or versions
are free to vary separately. Keep all eligibility tests fixed. This is
a sensitivity analysis on a product of observed ranges. It provides
neither frequentist coverage nor a guarantee about another build,
another run, workload selection or environmental dependence.

For each input use a single reference for every action. This is the
original parent for an increase and the whole merge for a protected
decrease. These two sets of inputs are disjoint. With nonnegative
tolerances, self-comparisons always pass. On each input, choose the
reference at its maximum and all other values at their minima.
This makes every test that can pass under any completion pass
simultaneously. The opposite choices give exactly the tests that pass
under every completion. Taking conjunctions over inputs and intersecting
with the fixed set of eligible actions preserves both conclusions.

The best edit count on the larger set and the best edit count on the
smaller set are therefore **attained** lower and upper bounds on the
minimum under this uncertainty model. Count no solution as infinity.
A fixed action is optimal for every completion precisely when it belongs
to the smaller set and achieves the lower count. The two extreme
completions prove necessity. If the two counts agree and are finite,
at least one such action exists. If they are both infinite, every
completion is infeasible. Neither statement implies that all optimal
ties on the medians persist.

## Report

* For all alerted inputs together and the previously specified caps,
  report the two extrema, the median answer, the candidates that pass
  under every completion and all actions optimal under every completion.
  Keep the witness and gain requirements of each case separate. Include
  both output modes of #165760. Here use the five targeted workloads as
  in its plan, excluding the shallow-path negative control.
* For the three four-member studies, repeat with the independently
  rebuilt whole replacing W throughout, including as a reference for
  protected improvements. Check that the witness status of W is
  unchanged. Also repeat with each distinct benchmark name omitted in
  turn, together with all of its configurations. Apply the same removal
  to protected gain inputs. Omit empty target sets and say when a case
  has only one benchmark name. For #165760 omit each targeted workload
  family in turn, treating both hello profiles as one. Do not mix
  object and link modes in a single intervention.
* In each source study also report the number of same-binary triples
  for which both of the other counts can exceed a common reference
  drawn from the triple, at the margins of [the CI
  check](../replication/PLACEBO.md). Include repeat builds separately
  as triples. Count shared measurements between output modes once.
  Do not use the resulting frequencies as estimated service error rates.
* Check the extrema and the set of uniformly optimal choices against
  an independent enumeration of small discrete completions with ties,
  shared references, eligibility restrictions and impossible cases.
