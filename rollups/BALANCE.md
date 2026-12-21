# Balancing the opportunity to see a second match

Exploratory extension on 21 December 2026 UTC. We know the original
73 complete panels, the 31 positive events and the unbalanced comparison
with 4,691 unflagged configurations in 71 rollups. These controls can
offer many more chances of seeing a match and weight benchmark names
differently. This addition holds these opportunities fixed. It does not
change the endpoint, remove noise in the parent or identify a false
positive rate. It precedes evaluating this particular contrast.

For every complete x86-64 panel group the original increases and the
fully measured unflagged configurations by benchmark name. Both groups
use the same parent and the same set of members. For each benchmark
take the smaller group size r. Drop strata with r = 0. Select r
configurations uniformly without replacement on each side, independently
over sides and strata. Aggregate selected keys across the strata of each
rollup before choosing the best member. A member hit always uses its
original positive flag. Use the same rule even when the whole merge
did not flag the key.

Compute the exact probability of a gain within a side, with rollup
weight one. A rollup can have a gain only if it has at least two selected
keys. Report both all nonempty and at least two. Also give the expected
union and gain fractions. Integrate over the choices exactly by counting
ways to get each vector of matched counts including union size, or by
equivalent recursion. Compare with explicit enumeration on small cases.
Repeat requiring a strictly positive but unflagged shift for the controls,
and stratifying by both benchmark and scenario, alone and in combination.
Publish the support, exclusions and both sides, regardless of direction.

Choosing the controls based on the measured whole still conditions on
correlated outcomes. They may have offsetting effects or be near a
threshold. Different profiles can remain. Expectations are over a
specified resampling of a finite observed table. They are neither
permutation p-values nor independent trials.
