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

## Results

All 180 settings finished on one assigned logical CPU in 1,782 s.
The [record](../results/serial-images) contains 148,135 pipeline
invocations, of which 128,400 were reassessment calls. Costs include
recording alternative nominations, inputs after the first useful
alarm and negative controls. This is a timing study on a shared
host. The build used GCC 14.2 and SSE4.2. The source revisions,
program and image hashes are in the machine file. This run used
six historical operations, 20 triples, and the same three-stage
design as the earlier comparisons.

### From the first signal to a supported action

Use all 120 mixtures in each row. Early and silent count first
alarm failures. The first three rows change the monitoring or
confirmation rule. Two high live readings use the original iid
confirmation. The next row keeps the paired alarm but also
uses iid cutoffs. The remaining rows use randomized order
cutoffs. Opposition is the subset of issued reports also
supporting the stronger claim in confirmation. The two final
columns require support in **both** execution orders, first on
the 200 BSDS500 test photographs, then on the 100 DIV2K
validation photographs with per-pixel limits.

|Method|Early|Silent|Timely|Proposed|Issued|Opposition|BSDS|DIV2K|
|---|---:|---:|---:|---:|---:|---:|---:|---:|
|Paired alarm, order average|0|5|115|72|49|36|49|45|
|Only eight in a row|0|15|105|68|46|34|46|42|
|Two high, iid|25|0|95|63|52|–|52|50|
|Paired alarm, iid|0|5|115|72|59|–|59|54|
|Keep default fixed|0|5|115|72|42|34|42|38|
|One deadline switch|0|5|115|72|49|36|49|45|

The median delay was eight inputs for the primary procedure,
two for the original live-only procedure. Monitoring used 5,884
executions against 2,955. Its interrupted-run clause gained
three reports without loss over eight consecutive votes, settings
178, 37 and 41. In all three the uninterrupted rule stayed silent.
The first alarms were at positions 20, 15 and 24 respectively.
Against the two-high iid procedure, paired monitoring and
order-calibrated confirmation together gained four and lost nine
reports supported on both sizes. With the paired alarm held
fixed, replacing iid with order-calibrated confirmation lost
nine and gained none. The two inferences have different targets.

On 20 untouched settings the primary alarm never fired. Two high
live readings signaled on five. Across 20 all-forward changes
the primary procedure stayed silent and two highs triggered
once early. On 20 all-reversed releases every paired alarm
triggered after the switch but the pilot nominated no singleton
or pair. The three-edit action is outside the family.

Thirty-six of the 49 decisions restored one edit. Thirteen
restored two with all stages protected. Seven of those 13
approved a smaller action for some other deadline choice. All
seven retained support at both sizes. The rule gained seven over
a constant repair on both panels, losing none. The one-switch
rule reproduced the chosen actions **at all eight masks on every
issued setting**. This is a limit on the evidence for a more
expressive policy. It does not undo the gain over one fixed action.

### Localization with fewer trials

The detection procedure and its 115 timely cases are fixed in this
comparison. Fifty-six reversed one operation, 59 reversed two.
First measures whether the top suspect was reversed. Set checks
whether the first as many positions as there were reversed
operations recover those operations exactly. The count is known
to the evaluator only. Kept requires that both available
positions together contain all reversed operations. The last
column requires support in both assessment orders at both sizes.

|Two-candidate ranking|First|Set|Kept|Pilot plus confirmation calls|Nominated|Supported|
|---|---:|---:|---:|---:|---:|---:|
|Last two normalized deficits|115|115|115|5,124|72|45|
|Last two mean times|95|78|85|4,396|58|38|
|Mean excess over warm median|112|112|114|5,072|71|44|
|Eight matched differences|114|114|114|5,124|72|45|

The projection gave the same 72 nominees as the full pilot
with 1,035 fewer charged calls (6,159 to 5,124). In all these
rankings the full pilot was actually measured. Verification
consumes only the designated observations. A four-arm physical
run could change the timings. The perfect recovery here is on
large controlled changes to individual stages with their exact
boundaries visible. A known reversal can be unimportant to a
contract. Correctly ranking every timely case led to only 45
reports with support on both panels.

### What fails on a larger input?

The full 49 reports retained valid outputs and the required
relative saving for the default action. At fixed limits only
14 hit the job target in each order and **none** retained
the default with every stage protected. Per-pixel limits
increase the time budget by about 2.70 to 6.74 times. With
these limits, 48 met the job target and 45 also met all local
limits. All 45 retained the complete rule. The four losses
involved constant actions. Each ordered pair below lists
control first, then control last. A majority needs 51 of 100
images independently in each order.

|Setting|Job hits|Hits with all deadlines|Lost condition|
|---|---:|---:|---|
|22|50, 55|46, 44|Job and stage|
|169|80, 89|28, 38|Stage|
|16|82, 84|42, 54|Stage|
|136|72, 75|23, 17|Stage|

A separate run in reverse order visits a different machine
history. These checks give new evidence of utility without
observing both potential responses on any earlier request.
Changing permission to time per pixel changes the contract.

## Reproduction

Recompute from the raw orders and measurements without the photographs.

~~~sh
python scripts/serial_images_study.py --out results/serial-images --verify
python -m pytest tests/test_serial_images.py
~~~

For new measurements prepare the [native libraries](imaging.md)
and BSDS500 data as in [the physical trial](physical.md), install
the stated Pillow version, and use one available logical CPU.
The published hashes check both the source and decoded images.

~~~sh
taskset -c 0 python scripts/serial_images.py --fetch
python scripts/serial_images_study.py
~~~

The separate [range analysis](order-range.md) was designed while
these measurements were running. No endpoint from that analysis
is used to issue a report here.
