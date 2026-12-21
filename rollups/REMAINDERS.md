# Does an additive projection contradict an observed build?

Exploratory extension on 21 December 2026 UTC. We have observed and
used the complete service panels, their additive residuals and the
projection decisions. In particular the bundle-anchored estimate for
#165760 requires removing all 24 members even though 19 of them, when
tested alone, were unflagged on the 158 inputs. Here we audit that
problem across all events. We have not tabulated its frequency. No
unseen event sample or independent validation is claimed.

For each complete event and each member i, ask if a state retaining
just i clears the original positive flags. For this purpose only,
the recorded P+i is the actual observation of that state. It has the
same parent P and base values, subject to the differences between
try and main builds. Do not interpret it as an actual subsequent revert.
Use all original flags. Repeat using primary, full and incremental
subsets, and the same 0.5% floor on both sides.

1. For each key, hold back the P+i count. Predict the displacement
   of the version retaining i by starting at W and subtracting the signed
   displacements of every other member tested alone. Repeat after setting
   the other members' unflagged displacements to zero. Baselines use
   zero displacement (P) and the observed displacement of W. Never
   predict using the retained member itself. In particular, adding
   the effect of i to P is a lookup and is not evaluated as prediction.
2. Count the members whose entire target set would be judged clear.
   Compare with which P+i actually have zero positive matches. Report
   both directions of error, the number of events with each type of
   error, event-weighted errors and differences from the constant baselines.
   Report whether errors also occur in rollups with at most five members.
   Counts within one panel share the residual. Do not interpret them
   as independent errors. In particular, the unfiltered signed error
   in instruction units on any key is exactly the same for all i.
3. Hand both original additive projections the actual P+i observations
   at n−1 removals. Keep W and P fixed as before. Do not change any
   predictions for removals of between one and n−2 members. Recount
   minimum predicted edit cardinalities and their disagreement. If the
   initial optimum was below n−1 it cannot change. Otherwise, the
   corrected optimum is n−1 if some P+i has no matches, and n otherwise.
   This is a consistency check on a prediction at a known endpoint.
   Interior choices need their own evidence.
4. Do not extrapolate this check to one-member reversals inside large
   rollups. Only the two-member case has both singleton deletions observed.
   The source-built experiments provide separate tests on other deletion
   sizes.
