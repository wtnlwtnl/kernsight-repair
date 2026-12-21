# Does additional coverage change the measured choice?

Exploratory extension, 21 December 2026 UTC. We know all service panels
and the 24-state results on the five diagnostic tasks for #165760.
Local repetitions and measurements of some staged edits on the 31
configurations are under way. We have no counts for the single removals
on those 31 configurations or any local measurements of the three
four-PR source experiments. This addition leaves [the original decisions](../DECISIONS.md),
[the panel selection](../repair/transfer/PLAN.md) and [the comparison
of removals](../repair/removals/PLAN.md) intact.

## From investigating to choosing

A team focusing on the alerts that led it to a first PR might overlook
a different reason to change its plan. A match and the effect of a
deletion can disagree, so we check the decision on actual versions.

* For [#162859](../powerset/PLAN.md), [#164224 and #166613](PLAN.md)
  use all 16 subsets. The cost of an action is the number of PRs
  removed from the full rollup. Use the **14, four and four** original
  upward flags, respectively. Start with cost alone. For #162859 also
  impose the documentation requirement, then that requirement and the
  four gain protections together. Hold these additional conditions fixed
  as we vary which alerts to protect.
* For #165760 use the same 31 keys as the workload study. Ask the
  narrower cost-only question of keeping the current merge or deleting
  one of A, B, C and D. These five measured versions do not span all
  possible single removals. Do not include a replacement, a combination
  or the parent as an option. Even a preferred deletion can sacrifice a
  required behavior. The five earlier diagnostic inputs do not enter
  this calculation.

The primary comparison uses medians at 0.2% over each input's own
reference. Use the other three fixed caps and the adverse extremes
of the triplicates as sensitivities. A version compared with itself has
zero excess. Retain all optima. Order actions only by the number of
edits, without breaking ties.

1. Protect just the keys matching a best member in the selected panel.
   If there are positive ties, show each leader. With no matches use the
   empty set, a diagnostic baseline with no alerts protected. Then
   protect all matched keys U, then all original alerts D. Use the local
   measurements even if the original service increase did not recur.
   Retain cases with no new keys as checks.
2. For each expansion, show the earlier and later minimum, the full list
   of minimizers, and whether the minimum rises, becomes impossible,
   loses ties only, is unchanged, or stays impossible. Also show how
   many feasible actions remain. All statements concern this menu.
3. How many of the alerts are needed to force the **same set of optimal
   actions as D**? Find the minimum number and a witness. Repeat
   grouping alerts by benchmark name so all its alerts enter together.
   Over all subsets, count distinct optimal sets, including infeasibility,
   and retain the distribution by subset size. Include the empty subset
   separately, with all fixed requirements still imposed. The counts
   describe the decision table. There is no uniform prior on what
   engineers care about. Do not count subsets as independent observations.

## Why the check is exact

An action must pass every protected key. Expanding a protected set
can only remove feasible actions. If an earlier optimum stays feasible
the minimum cannot change. Otherwise it must rise or become impossible,
assuming it existed. In particular two feasible optima on nested
objectives cannot have the same minimum and disjoint sets of actions.

Keep the fixed conditions. If the full minimum is `m`, consider all
eligible actions costing at most `m` that fail at least one alert in D.
To preserve the full set of optima, a reduced checklist must contain a
failed alert for every such action. Otherwise it lets in a cheaper
action or an extra tie. This is also sufficient, since an optimum for
the full list remains feasible on every subset. When the full problem
has no solution, the checklist must exclude every eligible action.
A benchmark group excludes an action when any key in the group fails.

Compute the exact distribution by processing one target at a time.
For each subset size and set of feasible actions, keep its multiplicity
and one representative checklist. Excluding a target leaves the action
set fixed. Including it intersects that set with the passing actions.
Merge equal states, adding their multiplicities. Check the counts against
binomial coefficients. Check minimality separately using the exclusion
criterion above. A small checklist certifies this particular measured
decision with hindsight. It offers no guarantee for new actions or
workloads.
