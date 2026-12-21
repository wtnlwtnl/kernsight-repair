# Do later changes offset a substantial fraction of the increase?

Exploratory sensitivity dated 21 December 2026 UTC. The seven action
records, the reversal counts, directions and magnitudes are known.
Motivation comes from Sun and Kan, [*From Code Changes to Slowdowns*,
arXiv:2611.36905v1](https://arxiv.org/abs/2611.36905v1), Sect. 5.2. Those
authors replay database workloads on both the introduction and fix
boundaries in interleaved blocks. Their attribution requires offsetting
at least half the log slowdown, along with a bootstrap criterion and
checks of the reference workload. We borrow the half-size comparison
alone. We have published instruction counts on different parents and
no such blocks. We cannot run their attribution test.

For all configurations in [actions.csv](../results/actions.csv), let
P and W be the original parent and whole counts, and J and K the counts
immediately before and after a subsequent comparison on the same key.
The initial change must be flagged and positive. Require

    log(J/K) >= 0.5 log(W/P)
    equivalently J² P >= K² W.

Use exact integers. Also check equality or better against the *full*
log increase. Repeat the comparison for those configurations where the
targeted member matched, replacing W by the isolated member count.
Give both raw counts and the intersection with a flagged decrease at
the subsequent comparison. Keep missing keys separate. Report how
often J differs from W by at most 0.2% for context, and show that
subset separately. This selection is exploratory and can depend on
unrelated intervening edits.

Keep each later comparison separate. The two stand-alone reversals and
one reversal in a rollup are the intended tests. The direct trial of a
new optimization in the pilot is informative about specificity. A
reimplementation is a different action for which we do not generally
expect a decrease. None of the ratios proves that a given defect has
been fixed, that other changes had no effect, or that performance at
K matches performance at P.
