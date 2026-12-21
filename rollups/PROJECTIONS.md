# Diagnostic for additive rollback projections

Exploratory, chosen after viewing the complete-panel and action tables on
21 December 2026. The primary endpoint is unchanged. No intervention on any
hypothetical subset took place. The purpose is to test whether even the
*direction of advice* depends on the convention used for unmeasured groups.

Suppose a base has counter a, a bundle changes it by d, and its isolated
members change it by d_i. For removal of S, compare two projections of the
remaining change.

* Start at the measured bundle and subtract the sum of d_i in S.
* Start at the measured parent and add the sum of d_i outside S.

They differ by the observed additive residual, regardless of S. The second
can miss an observed alert when S is empty. The first can predict a remaining
alert even when every member has been removed. Count both endpoint failures.
Use the known bundle for no removal and the original base for full withdrawal
in the search. There is no claim that a later actual revert lands on this
parent. For proper subsets retain the formula, including negative member
effects. Hold the original reference and relevance threshold fixed. Only
protect configurations already flagged. Count a positive residual as an
alert when the corresponding service rule passes.

Report the smallest projected removal count for all flagged configurations,
primary benchmarks only, full builds and incremental builds (if present).
Inspect single-member disagreement, including the member with most matches,
and compare the two anchors and different scopes on the *same* events.
Different minimum sizes cannot come from tie breaking. Equal sizes need
not denote the same subset. The observed relevance rules are not a
service-level objective, and these calculations cannot justify a patch
or a claim of validated minimum repair. Publish the complete rows, not
only cases where projected answers differ.
