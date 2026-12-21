# Agreement on the same comparison

Exploratory follow-up, 21 December 2026 UTC. The separate platform totals
are known. Of the 41 rollups with whole-merge flags on both platforms in
the previously paired domain, 11 have gains on each architecture, with
ten events in common. A common event need not involve the same member
on the same configuration. We have also seen how strongly a simultaneous
cycle flag filters the instruction signal.

Use the x86-64 complete panel as the starting point as in the paired
analysis. Require the same configuration apart from target, matching
base statistics within platform, valid data for each member and an
instruction flag for both whole merges. Report row and cell intersections
and disagreements on this fixed set. A conservative check should survive
giving *any* disputed entry to *any* potential best member.

* For each member take the intersection of its two sets as confirmed,
  the symmetric difference as undetermined and the remaining cells as
  nonmatches. Compute the minimum and maximum additional coverage over
  all binary resolutions as in DESIGN.md. The lower bound is positive
  precisely when **no** member could cover all confirmed cells, even if
  credited for every disputed match in its own row. Distinct metrics may
  be informative in different ways. This quantifies sensitivity to the
  choice of signal without assuming a common causal truth.
* Repeat this check on the 82 x86-64 keys passing both whole-merge
  counters, treating instruction and cycle evidence as the two definitions.
  Neither counter is a gold standard.
* As a joint stress test, intersect the shared architecture domain with
  x86-64 flags corroborated by both five-position fits. Separately check
  0.2% and 0.5% floors required on both platforms, with the floors applying
  to the whole merge and each matching member. Report every denominator.
  No redefinition of the primary cohort. No training or optimization.
