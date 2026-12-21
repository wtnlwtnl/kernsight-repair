# Can changes located without rollup dates support the same diagnoses?

21 December 2026 UTC. This follow-up was specified after seeing the
[centered, one-step analysis](HISTORY.md), service results, controls and
projections. No Rust sequence has yet been fitted here with either of
the methods below. Tests on toy numeric vectors established the package's
indexing and type of return value. This is a robustness study, not a
second primary endpoint or an independent evaluation of detectors.

A single split in a ten-observation window has two limitations. An
isolated shift near one edge may take the only available split. And
placing a window around a reported rise gives the fit considerable
information about where to look. We ask how many opportunities to find
additional matches remain when cuts are located on the whole series
before inspecting the merge position. The detectors may return no cut.
The direction of the adjacent change alone is insufficient.

## Freeze the methods and settings

Use the [Costa et al. comparison](https://arxiv.org/abs/2610.09023v1),
[their declared defaults](https://github.com/mtucci/changepoint-performance-regression-study/blob/77b2f2bdacac5f93275bd21415636162111b262c/rq3/default_methods.txt)
and the associated TCPDBench
[scaling](https://github.com/SimonEismann/TCPDBench/blob/828e51cdc9cddf95c5fa6438171a5cb36d7043e8/execs/R/utils.R)
and [wrapper](https://github.com/SimonEismann/TCPDBench/blob/828e51cdc9cddf95c5fa6438171a5cb36d7043e8/execs/R/cpdbench_changepoint.R)
as references. Use the two preselected algorithms on raw counts centered
and scaled by their sample standard deviation, separately per observed
run. R `changepoint` 2.3, `cpt.mean` with normal statistic and MBIC.
Use binary segmentation (BinSeg, Q=5) and PELT. No penalty tuning or
oracle selection. Record package warnings, including a possible
BinSeg cap. A constant series has no break. Keep failures explicit and
do not convert them into negative predictions.

## Full-history comparison

1. Take all 878 x86-64 histories across the 790 master positions. Split
   at every missing or interpolated observation and keep every contiguous
   run of at least 24. Do not pass merge status to the fitting code.
   Exclude terminal indices supplied by the package. A cut c after c
   observations identifies the next observation as the start of the new
   segment. An up cut has a strictly higher new segment mean, evaluated
   on the raw counts. Match only the exact boundary. Record all cuts.
2. Require the original exact identities of P and W, matching counts at
   single precision and at least five observed positions on each side.
   Compare the supported primary flags and fully observed unflagged
   same-benchmark controls in the 73 complete panels. Count support by
   each detector and by both, then repeat the coverage calculation on
   retained rollup flags. Use each panel once per rule. Retain the
   original member test, which has no history for an isolated PR.
   Report the count with no retained trigger as well as the conditional
   fraction with a gain. A comparison with the original 73 uses their
   original denominators and counts zero retained when none survive.
3. For each restricted target check whether the set of best individual
   members still intersects the original set of maximizers. If using a
   best member from the smaller target on the full set of reported
   increases, report minimum and maximum loss over ties. No member chosen
   on an empty restricted target. This is a retrospective comparison among
   recorded choices, with no implication that a team knows the winner.
4. Also take the two cuts agreeing on an upward step as the trigger on
   all 351 rollups without requiring a Rust flag. Keep the same timeline
   support checks, list triggers inside and outside the original flags
   and report how often the entire resulting panel has member data. For
   complete panels repeat the main match calculation. No unobserved
   member is a negative observation. A jump need not coincide with a
   service flag and neither is a truth label.

## What can be seen sooner?

Take the same primary flags and controls. Use exactly 24 consecutive
positions before W. Refit the two models on those 24 plus 1, 3, 5, 10
or 20 positions beginning at W. Use common support across all five
horizons, checking the same exact endpoint alignment. Center and scale
each prefix anew, never using a later observation to fit an earlier
prefix. Count exact upward cuts at W and recompute the same outcomes.
Show how often support appears and later vanishes. Count the joint
condition twice only when it is true at both specified horizons.
These are chosen look-back and follow-up lengths on known alerts.
Neither retrospective exact alignment nor an apparent early cut is
an estimate of online precision, recall or delay. Do not pool repeated
horizons as independent assessments.
