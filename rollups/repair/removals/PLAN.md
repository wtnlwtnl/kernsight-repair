# Does a match distinguish useful removals on the original workloads?

Exploratory comparison specified on 21 December 2026 UTC. We have
seen the service data, all 24 versions on the five probes, the parser
tests, some local repetition results and part of the workload study
(Both and part of Whole). There are no observations of these removals
on this panel of 31 configurations at the time of writing. This adds a
comparison on the **same** rollup as the staged repairs. Nothing from
this exercise can turn it into an independent replication.

## Fixed input

Use all 31 configurations, with their archived match identities, from
the [transfer panel](../transfer/PLAN.md). Keep the same W and actual
parent P, commands, controlled versions and three fresh processes per
version and key. Rebuild the four previously measured single removals
from the [factorial study](../../factorial/PLAN.md). Keep the other
23 members on W. Record the source digest, all tool hashes and whether
the compiler and library bytes recur. Include keys on which W no longer
exceeds the local limit. Do not select observations by the local effect.

| Member removed | PR | Prior label | Matched among 31 |
|---|---|---|---:|
| A | #165458 | Z-111 | 20 |
| B | #164217 | A-011 | 9 |
| C | #165569 | A-101 | 1 |
| D | #165047 | A-110 | 3 |

These four changes accounted for all the matches on this panel. There
are 15 keys with A alone, five with A and another member, eight with
one of B, C or D alone, and three with no match. A is an important
simple baseline because it is the most common match by far. There are
16 benchmark names, some contributing several configurations.

## Outcomes

Use medians. Define a useful decrease as a drop of **at least**
0.2% of W in measured instructions. Define an increase symmetrically.
No performance label endorses removal of a feature. In the earlier
checks each deletion lost a required behavior.

1. Primary question. On the eight additional keys, compare removing
   the matching PR to removing A, reporting counts of useful drops
   and the difference of the two costs divided by W. Report every
   case with the benchmark name. Do not count eight independent draws.
   Also check whether the member's removal outperforms **every**
   nonmatching removal by at least that same margin. Use a common
   denominator W. On the 15 A-only keys check the converse.
2. Across all 124 member--key pairs, give the drop, increase and
   intermediate counts for matches and nonmatches, overall and
   within member. For the five shared keys keep the two removals
   distinct. Show the three unmatched keys. Report effects of both
   signs even when W was cheaper than P.
3. Also ask which removals recover the 0.2% limit against P on keys
   where W misses it. Keep recovery distinct from a drop relative to W.
   Repeat at 0.1, 0.5 and 1%. Use integer comparisons. Repeat the drop
   checks requiring the result across all observed counts, using the
   least favorable extrema for each decision. These are observed
   ranges, not population intervals.
4. For a further decision check rebuild R-010, the minimum edit set
   on the five probes with the spelling requirement and executable
   output. Compare with W and P on the same keys. Report every cost
   failure. This is a separate candidate with known diagnostic losses.
   It is not a fifth single deletion and cannot count as a successful
   repair of all behaviors.

A member's individual effect in the service and its removal effect
here can disagree for several reasons including the change of source
background, compiler build, workload revision and measurement system.
We cannot infer which of these caused disagreement. All planned
variants remain in the denominator if observations are missing.
