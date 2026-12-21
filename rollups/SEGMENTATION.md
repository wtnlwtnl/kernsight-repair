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

## Results, conditional on the settings above

The [full fits](results/segmentation_fits.csv) used 878 contiguous
runs totaling 544,987 positions. No fit failed. BinSeg reported its
five-cut limit for 32 runs. It found 485 upward cuts and PELT 518,
including those at positions other than the rollups. On 248,738
eligible rollup–configuration boundaries across all 351 rollups,
the methods both located an upward change at 32. Every one was
a service flag. Nine rollups had at least one such cut, including seven
with complete data on all these keys. See
[triggers](results/segmentation_triggers.csv).

On the 73 complete original panels the two methods jointly retained
28/1,270 flags and 0/4,677 supported controls. None of those seven
retained panels has a gain. The more restrictive rule changes the
question. We cannot infer that the remaining alerts were false, or
that a team interested only in persistent steps would want to
investigate all the other alerts. Both the long history used to
estimate scale and the opportunity to split earlier or later can
matter. Neither full-history segmentation nor the centered fits
provide a reference standard here.

| Observations from W | Joint exact cuts on flags | On controls | Eligible rollups | With gain | Different best PRs, no ties in common |
|---|---:|---:|---:|---:|---:|
| 1 | 0 | 0 | 0 | 0 | — |
| 3 | 605 | 165 | 49 | 12 | 5 |
| 5 | 623 | 179 | 50 | 12 | 4 |
| 10 | 610 | 154 | 49 | 12 | 3 |
| 20 | 495 | 107 | 46 | 13 | 4 |

These shorter fits include 24 positions before W. Their common support
is 1,226 flags and 4,583 unflagged controls. BinSeg 2.3 only considers
locations strictly before `n-2`
([source](https://github.com/cran/changepoint/blob/f9d423705b2d8510c419e6f6c92093adaf05b021/src/BinSeg_one_func_minseglen.c#L94-L110)).
It cannot place a cut at this boundary after just the W observation.
PELT alone supports 565 flags at that horizon. Of 720 flags receiving
joint support at least once, 231 lost it at some later horizon. From
5 to 20, 178 flags lost joint support and 50 gained it. The count of
supported flags can decline while the number of rollups with a gain
increases. Both change because the actual set of configurations changes.

For example, the seven members of
[#165244](https://github.com/rust-lang/rust/pull/165244) include
[#164484](https://github.com/rust-lang/rust/pull/164484), with the
largest service coverage (77 of 108), and
[#163359](https://github.com/rust-lang/rust/pull/163359), with 16 of 108.
The full fits agree on two of the flags, both matched by the latter PR
alone. They concern optimized full builds of `serde_derive` and `cargo`.
Taking the best member on this restricted target back to the larger
original target loses 61 matches. This is the largest such loss,
selected after scoring. On the shorter series at 3, 5, 10 and 20
follow-up positions the winner is the former PR. The
[weekly report](https://github.com/rust-lang/rustc-perf/blob/ee091931ffa5a28947ea277053ad1545aaadad9e/triage/2026/2026-11-02.md#L43-L69)
discusses both PRs and describes an accepted metadata size trade-off
on #164484. Neither the number of matches nor the persistence of a
change decides which PR to undo.

## Replay

From `rollups/`, `python -S src/segmentation.py` checks the frozen cuts
against the input series. Each row in [the compressed file](history/cuts.txt.gz)
has three pipe-separated fields. The first is the event (0 for full
runs), cell, first timeline index, number of post observations (0 for
full runs) and a SHA-256 over the exact counts passed to R. The two
following fields list a status and cut indices for BinSeg and PELT
respectively. An index equal to the length of the series is excluded.
The returned directions use integer arithmetic. The [per-key table](results/segmentation_keys.csv)
uses `+`, `-` and `0` for an upward, downward or absent/level cut at W,
with BinSeg first. `na` means the history is unsupported. The
[panel](results/segmentation_panel.csv) and [summary](results/segmentation_summary.csv)
tables distinguish 0 (full history) from a shorter fit. `conditional`
averages over rollups with a retained flag. `unconditioned` averages
retained gain as a fraction of each original target over the original
73, including zeros.

To rerun the detectors rather than checking previously fitted positions,
install R (tested on 4.5.0 for Debian 13), zoo (1.8-14) and
[changepoint 2.3](https://cran.r-project.org/package=changepoint).
We used the CRAN source archive with SHA-256
`19a8b009d807c6be3f124b336a10e9d1e81077682abe63cfab72a3c51dbb682d`.
This optional run uses [locate.R](src/locate.R) and no network. Use a
new filename for each run. With the same software the decompressed
files should agree exactly.

```sh
temp=$(mktemp -d)
python -S src/segmentation.py --fit "$temp/new.txt.gz"
python -S src/segmentation.py --cuts "$temp/new.txt.gz" --output "$temp/tables"
gzip -dc history/cuts.txt.gz > "$temp/original"
gzip -dc "$temp/new.txt.gz" | cmp "$temp/original" -
```
