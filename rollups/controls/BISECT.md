# Bisection with an observed outcome for every prefix

Exploratory comparison added on 21 December 2026 UTC. We know the
archive and have begun local measurements of the separate large rollup
and CI archives. None of the three four-member subset studies has
started its stage-1 build or profiling. We add this baseline now because
these measurements, unlike isolated PR comparisons, can support an actual
test of every chosen subset. No forecasts or simulated group labels
are needed.

Take the three rollups and cost objectives from [the controls](PLAN.md).
A trial asks whether all the original alert keys clear the same
tolerance relative to their respective local parent costs. Use the
medians, the repeat-range sensitivity and the same four margins and
transferred limits. Include the original roster order and enumerate all
24 permutations per case. A permutation specifies a hypothetical order
of adding the included patches. The measured source is always the same
for a given subset. We assume compatible patches and never reorder
conflicting hunks. Do not interpret this as the historical commit order.

* First check the full rollup. If it passes, return it. Otherwise check
  the parent. On these cost-only objectives, the parent always passes.
  Locate adjacent passing and failing prefix lengths by testing the
  midpoint rounded down and retaining the half-interval with differing
  endpoints. This does not require monotonicity but need not locate the
  first failing prefix. Check the actual full set minus just the change
  at the boundary. Report failures, including lost opportunities for a
  different one-edit solution.
* If this fails, reapply the same bisection to the retained ordered
  changes and continue until passing. Removing the last change would
  give the passing parent, so termination is guaranteed. Record the
  solution size, agreement with the smallest measured size, unnecessary
  removals and distinct subsets queried. Cache results throughout.
* Compare with the observed full table and the previously planned
  baselines. Keep the full order-level records. In a separate sensitivity,
  repeat the search using only the first measured process per state and
  key and score its result on three-process medians. This is a check for
  instability. It uses an overlapping reference, not fresh validation.

These are replays of a deterministic decision rule under measured
outcomes. We do not represent them as a probabilistic flaky-test finder,
a method to minimize elapsed time or tests of actual maintainer choices.
An order, tolerance or process repetition is not an independent rollup.
