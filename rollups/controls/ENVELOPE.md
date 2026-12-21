# When can we trust agreement between two projections?

Added 21 December 2026 UTC, before the three four-member source
experiments were measured. We have seen the service data, source and
pilot compiles, the all-but-one checks, partial two-setting CI
repetitions and early data from the separate 24-member rollup.
This is an exploratory question suggested by those results. Retain
the outcomes even if the agreement rule is useless or misleading.

## Claim to test

Write f(T) for the cost of a version retaining T of the members at
a single input. A value on a finite Boolean cube can be written as a
sum of coefficients h(J) over J contained in T. Set h(empty) to the
parent and h({i}) to the measured change on adding i alone. Each
higher-order coefficient is the value at J less the sum of coefficients
of its proper subsets. Call the total of all higher orders R. It is
the observed cost of the whole minus the parent and the singleton effects.

If all higher-order coefficients for a key are nonnegative or all are
nonpositive, then the two additive projections bracket f(T) for that
key. The projection from the parent includes none of R. Subtracting
removed singleton effects from the whole includes all of R. This holds
separately per key. Between two and n−1 retained members the bound is
sharp given just those inputs. Assign the residual entirely to a pair
inside T or to a pair involving a removed member. If the hypothesis is
dropped, two such coefficients can also cancel or have opposite signs.
There is no distribution-free prediction guarantee for those states.

Treat this as an assumption to falsify. Violations can arise from
measurement noise as well as true interactions. At a given tolerance,
predict clear only when both projections pass on every protected input.
Predict failure if there is a protected input on which both fail. If
neither applies, measure the state. Report ambiguous, predicted clear
and predicted failing counts and both directions of erroneous prediction.
These are costs on the alerted inputs alone. A clear label says nothing
about functional behavior.

## Empirical evaluation

Use the three four-member experiments selected in PLAN.md. Use all
original alert keys, including keys on which the local rollup is within
the target. Do not estimate a success rate for an unseen population.

* Compute pointwise distances outside the two-anchor interval on every
  composition with two or three retained members. Give the six pairs
  separately. Additional check for any state still outside after widening
  the band with the extreme measured repeat ranges of P, W and the
  singleton observations, and giving the held-out value its full range.
  Use a single P variable in propagating each signed linear combination.
  Report excess beyond 0.2% of the parent separately. The extrema form
  a descriptive check. They do not form confidence limits.
* Use observed endpoints for all states retaining zero, one or all
  members. For each of the four previously fixed tolerances and the
  transferred service cutoff, compare actual and imputed decisions for
  the ten intermediate states and exact minimum sizes and ties. Record
  the number of additional subset measurements needed if only ambiguous
  states are measured. Contrast with measuring all ten and with using
  either raw projection throughout the unmeasured interior. Do not use
  tie-breaking to hide an infeasible option.
* A second strategy can use this information for ordering alone.
  With the six endpoint values available, test candidates in increasing
  number of removals. Within a size, try predicted clear, then ambiguous,
  then predicted failing. Break ties by ordered removed-member letters.
  Stop at the first measured pass. No prediction alone can rule a
  candidate out. Compare extra calls to lexicographic order and expected
  calls for a uniform permutation at each size. All orders return the
  measured minimum size. Give zero calls if the bundle passes. Report
  the separate cost of already knowing the six endpoints. Distinguish
  this starting information from that of the original search replay.
