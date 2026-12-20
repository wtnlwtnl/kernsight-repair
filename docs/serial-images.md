# Paired alarms, causal order tests and a new input scale

## Scope fixed before measurement

The first [order experiment](order-trial.md) found that the
absolute limits learned on 481 by 321 requests transferred poorly
to the full Kodak images. Scaling by pixel count recovered many
supported decisions on those inputs. The original control alarm also
fired in ten of twenty unchanged settings. We have seen all previous
image results. No results of any kernel on the new DIV2K inputs
were available at design. We have downloaded and checked their
formats, dimensions and checksums. This study has two aims.

1. Does the [serial procedure](serial.md) issue useful decisions
   with legitimate randomization before and after a change? Track
   performance through all stages, including loss to localization
   with a smaller candidate budget.
2. On a previously untested set of large photos, is it still
   possible to use a conditional rule learned at the small size?
   We ask first about a contract measured **per input pixel**.
   The identical rule with unchanged absolute deadlines is a
   diagnostic. The scaled contract explicitly grants more time
   on larger inputs and cannot be substituted after a deployment
   with fixed timeouts misses its deadline.

Use the same three-stage pipelines and all 180 historical
settings, with seed 20947129 for the public design. There are
120 mixtures, 20 all forward, 20 all reversed and 20 sham.
These are reused code changes. There are no 180 independent bugs.

## Record

* Use the same CPU kernels and build, single-CPU affinity,
  strict byte comparisons and four extra edge inputs. Randomize
  the order of settings. Use independent permutations of the
  200 BSDS300 training inputs for each setting. Reserve three
  warmups and 16 reference inputs on the prior binding. For
  each of the next 24 inputs draw an independent fair bit
  immediately before running both versions serially. Use it
  to select which slot is live. Before m+1 the live slot is an
  identical call to the prior binding. From m+1 it uses the
  installation. Draw m uniformly in 4..12. A sham has identical
  versions throughout. Do not use a seed for fair assignments.
* Preserve all pairs to score different detectors under identical
  measurement conditions, letting each see only the prefix
  through its first signal. Stop scoring that method on an early
  or missing alarm. Charge against a sham any alarm whatsoever.
  Run a common pilot of three new inputs by seven variants in
  random order for the methods reaching that point, after the
  monitored period. Enumerate the distinct nominations without
  consulting any subsequent outcomes.
* Take a separate **complete** confirmation schedule for every
  distinct nominated action, in random order. Use 26 new inputs
  for one edit and 13 for two, sharing tickets but no choices of
  order between actions. Each input executes the installation
  and all the nonempty subsets of that nomination. Arrange the
  non-control arms uniformly behind the installation, draw a
  fresh hidden system bit per confirmation row and execute this
  template or its exact reverse. Keep every bit and veto. There
  is no substitution or attempt to deploy the most favorable
  outcome across methods. The joint error bound is per preset
  serial procedure on the trajectories reached in this schedule.
  Failure during a release leaves a pending marker.
* Assess every nomination after all confirmations on two panels
  in random order. Use the 200 original BSDS500 test photos
  for comparability and all 100 validation images from the
  [DIV2K bicubic X2 release](https://data.vision.ee.ethz.ch/cvl/DIV2K/)
  for transfer. The latter are the provided inputs, 416,160 to
  1,040,400 pixels. Check source and RGBA digests, release only
  counts, times, equality flags and identifiers. For each new
  input run each nominated action and all its subsets under both
  template directions in randomized order, adjacent. Treat this
  as reassessment. The two histories differ.


## Compare

Primary outcome among the 120 mixtures is a complete serial
order-average report with a strict majority for every required
condition, separately in both reassessment orders. Give separate
counts for small and large photos, their intersection, both
controls on direction and all shams. Retain the order-opposite
subset. Report issued, retained, losses and gains on the exact
same settings. These are descriptive comparisons on fixed code.
An assessment can disagree even when the claim on the original
confirmation histories was true.

* Use the serial rule with the last two live inputs' projected
  deficit and all three candidates. Compare separately to the
  same test with just eight consecutive votes, ordinary two highs
  on the live series with the iid cutoffs, and the iid cutoffs
  after the serial alarm. The iid cutoffs have no joint order
  guarantee. On the primary pilot also evaluate holding the
  default action fixed or using the one-deadline switch. Do not
  reselect models on fresh data.
* At the primary alarm compare offering only the top two
  candidate edits using the same projection, decreasing mean
  time on the last two live requests, mean excess over the warm
  median on these requests, and median over the last eight
  paired differences divided by the respective job deficit.
  For the latter use (live−old)/max(0.20 times live total,
  live total−1.5 times summed medians) per stage with a common
  denominator per request. Give rank and top-two membership
  against reversed historical edits and corresponding support
  counts. The comparison reads only the four relevant arms in
  the seven-arm pilot. A physical four-arm pilot might give
  different results.
* The contract requires greater than 20% total saving versus
  the unedited installation and the 1.5 job and stage limits.
  For an input with A pixels multiply each absolute limit by
  A/(481 times 321) before judging any variant or subset. The
  scale uses the incoming area even when an intermediate image
  is smaller. All pilot and confirmation inputs have the
  original area. Require 101 of 200 on BSDS500 and 51 of 100 on
  DIV2K per orientation. Also count support on the latter with
  no rescaling and show how many proposals pass the relative
  threshold alone for the default action. No fitting to either
  test panel. Absolute fixed limits and limits per pixel
  are different service goals.

### Image credits

Use [the authors' release](https://data.vision.ee.ethz.ch/cvl/DIV2K/).
The image copyrights remain with their original owners.

* Eirikur Agustsson and Radu Timofte. NTIRE 2017 Challenge on Single
  Image Super-Resolution. Dataset and Study. CVPR Workshops 2017.
* Radu Timofte, Eirikur Agustsson, Luc Van Gool, Ming-Hsuan Yang,
  Lei Zhang, Bee Lim et al. NTIRE 2017 Challenge on Single Image
  Super-Resolution. Methods and Results. CVPR Workshops 2017.
