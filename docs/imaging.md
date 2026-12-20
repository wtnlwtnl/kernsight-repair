# Transfer to six native image operations

## Purpose and chronology

The headline change in the number of supported decisions comes mostly
from mixed releases of just eight pandas and NumPy routines. Repeating
these routines cannot establish transfer. Neither the Sakila nor the
engine results establish a frequent advantage over a single switch.
Here we test the original procedure on **different code, data and
native CPU operations**, including an actual flow of intermediate
results. We commit the plan before compiling or timing this program
and before comparing any outputs. At this point we have inspected
the GSO entries, source and dependencies, input file headers, the
PROJ plan probes and its warmup progress, and the original Polars
results including both preparation comparisons. No measurements
from this image panel have informed the tests.

The primary contrast is the change in the count of **complete
decisions with assessment support** when using the compact rule
instead of holding the initial choice fixed, on linked pipelines
with exact output agreement. Use the original pilot and confirmation,
at the nominal thresholds after the earliest alarm. Report gains,
losses, unsupported and total reports. The single switch, enumeration,
operating range, absence of reversals, alternative deadlines, separate
outputs and one-unit tolerance are secondary. Preserve this contrast
regardless of sign, including if the result is zero. These are a
census of selected cases, not independent draws of software projects.

## Historical code

Use every 2024 entry for uploadcare/pillow-simd in the same
[GSO release](function-replay.md). Select by integration year in
the dataset, not author date. The seventh entry in that repository
is an older change to Reduce in 2019. Do not treat two successive
changes to Reduce as independent actions. In the
[range of eight commits](https://github.com/uploadcare/pillow-simd/compare/16bba2d6d1360463feddabc5ed77f878790330c4...6eacce97ad57a4d73e1c8795f99ecffa311e3b57)
separating the parent of the first change from the last one, the six
targeted operations change once each. Two intervening commits alter
conversion and band access. Neither operation will be linked. The
image type definitions and common allocation and geometry code are
identical. Pin and check each compiled source. Use the unedited
operator bodies and common support files in separate shared objects
compiled with GCC, -O3 and SSE4.2, on Linux x86-64. Call the C kernels
directly on four-byte RGBA pixels using a single-thread adapter.
Allocator calls in the operation are timed. The Python dispatch,
input construction and copying out the results are untimed.
Thread release and error handling use local single-process adapters.
Use ordinary valid data. Retain preflight or compatibility failures.
This does not reproduce the GSO grading harness or measure complete
Pillow installations.

Run in the following order, skipping the operations outside a triple.

|Operation|Revision|Task|
|---|---|---|
|Over|0514e205|Alpha composite an overlay with varying alpha|
|LUT|6eacce97|Apply a fixed three-channel color cube of side 17|
|Filter|2818b908|3 by 3 sharpening kernel|
|Blur|9e600233|Gaussian blur, radius two, three passes|
|Resize|b4045cf3|Bicubic resampling to half size|
|Reduce|75110399|Reduction by two on both dimensions|

Compositing, when present, is always first. The pipeline passes
each result directly to the next operation, with one execution per
stage and no extra binding changes. A second study runs the same
operators on the same input independently. Input sizes naturally
change along a pipeline. Use fresh outputs, common input and
parameters, and the original release's observed behavior as the
target. Other ABI, compiler and dataset choices may change results.

## Workloads and protocol

Use natural images from the Berkeley
[BSDS300](https://www2.eecs.berkeley.edu/Research/Projects/CS/vision/bsds/)
with the official 200 training and 100 test files. The decoded images
have 481 by 321 pixels or the opposite orientation. No segmentation
task or accuracy result is involved. Within each trial randomly
permute the training set, use the first three for warmup, then
20 to 28 for a healthy prefix, 12 after a switch, three for the
pilot and 26 for confirmation. Hold back the **entire** official
test set until assessment, in random order. Use a separate shuffled
binding order per request. Sample without replacement within each
phase, which means the example of an iid population law need not
hold exactly. All cases share these photos.

Across all 20 triples, enumerate the six ways to advance one or
two optimizations and reverse the rest. The installed binding differs
at all three sites. The 120 changes in each design are controlled
releases with real code and no added delays. Include one all-forward,
one all-reversed and one unchanged optimized trial per triple. In
total run 180 linked and 180 separate trials, with seed 19346217.
Match inputs, release direction, change point and per-input version
order across the two designs. Randomize which pipeline is first
per case. The designs are reported separately. Do not select the
more favorable of the two. One CPU per run. Neither the detector
nor the pilot sees the reversal indicators.

Use the first combined two-reading contract alarm with 16 warm
references and the original projection ordering. Before inspecting
assessment data, select the nominal rule using the ordinary 3 by 7
pilot. Confirm on 10/13 or 18/26 as appropriate. Require a saving
over 20%, total time at most 1.5 times the sum of the stage
references and the same multiplier at each protected stage. Reassess
on 51/100 votes for each condition. Record the full eight-binding
panel on each post-monitoring request to enable checks of alternatives
and held support. Charge only the required cells in decision counts.
Include the true measurement cost separately. Preserve inactive and
premature trials in the denominator, and run a diagnostic with the
switch revealed to identify lost opportunities.

## Visible output

Compare **every stage output** with the same stage of the installed
binding on that request. Outputs must match dimensions and all pixel
values exactly. The deployed binding defines compatibility, not
truth about the photograph. Keep candidates even if an early stage
breaks equivalence. They can receive neither a positive hit nor a
valid miss on that input. Use four additional generated input checks
with flat, patterned and asymmetric content for each variant. A
failed guard or a defective output in confirmation vetoes any policy
recommending the variant. Apply the same veto on assessment. Retain
diagnostic counts even if the verdict is uninformative.

Report separately the result when **each channel** at **every stage**
may differ by at most one on a scale from 0 to 255. This sensitivity
check was specified before examining outputs, motivated by numerical
rounding. Never combine it with the exact result to rescue a case or
count the same task as two independent deployments. The per-trial
timing guarantee does not justify searching for an output tolerance.

## Results on the original panel

Under the primary exact check, 112 of 120 mixed linked releases
raised their first alarm in time, six too early and two never.
There were 73 pilot proposals and 71 anchor decisions. Among the
latter, a full search over deadline assignments inside each nominee
could have met the vote requirements for 67. The rule issued 66 and
64 were supported on the 100 test photos. The corresponding fixed
action issued 46 with 44 supported. On paired support, **43** passed
both ways, **21** with the rule alone, **one** fixed alone and **55**
neither. Net gain 20 of 120, or 16.7 percentage points. The counts
include every release. Treating these as 120 independent code changes
would exaggerate the diversity of this experiment.

|Series, 120 each|Timely|Anchor|Fixed|One switch|Rule|Rule at five points|Exact endpoint supported|
|---|---:|---:|---:|---:|---:|---:|---:|
|Linked, exact|112|71/71|46/44|65/63|66/64|60/59|60|
|Separate, exact|110|65/64|42/40|56/55|59/58|55/53|53|
|Linked, one unit|112|90/86|56/51|82/75|83/76|75/70|70|
|Separate, one unit|110|86/83|53/50|75/71|78/74|71/67|69|

Slashes show reports and those supported. With exact outputs, both
forms of [enumeration](policy-controls.md) gave the very same
mappings as the rule in both series. The switch heuristic lost one
linked and three separate supported decisions and gained none.
Among 25 supported linked rules starting with a pair, four needed
both edits just for the job, 20 required a single protected stage
to force both, and one needed two together. In the separate
series the counts were five, 16 and three. On either series, neither
the 20 all-forward, 20 all-reversed nor 20 shams received a complete
report, at either tolerance. The [wider search](wide.md) can use
three edits.

* **Linked case 165.** The installation reverses improvements to
  the color lookup and box blur but advances the sharpener. Keep
  the sharpener. Restore the blur unless the lookup has a deadline.
  If the lookup has a deadline, restore just the lookup when the
  blur has none and both otherwise. All eight choices held on the
  test set through the entire reported 8.69 points. One switch would
  have restored both even when the lookup alone suffices.
* **Linked case 136.** A pilot on compositing, lookup and blur
  suggested restoring just the lookup when blur has no deadline.
  The exception failed confirmation and also lacked the required
  majority on assessment. Keeping the pair everywhere succeeded.
  This is the only fixed-only gain in the primary comparison.
* **Effects of sharing data.** Linked and separate trials used the
  same photos, changes and per-request orders but ran in separate
  periods. Of 120 mixed pairs the linked period went first in 73.
  Complete reports received support in both periods for 51 cases,
  in the linked period alone for 13 and in the separate period alone
  for seven. Revealing the switch and using the first two installed
  observations would give 64 and 60 supported complete reports in
  total, respectively. We do not attribute a difference in totals
  solely to chaining the operations.

### Were these actually compatible changes?

One optimization changed the observed bytes. On each of 60 linked
mixed releases involving bicubic resampling, changing just the
resampling version disagreed on **all 100** held-out images. The
same was true separately. Only 54 of the 60 linked cases also saw
that discrepancy on one or more generated checks for this action.
None of the other five single changes disagreed. Over the eight
variants and 100 test photos per release, 24,000 out of 96,000
variant-input combinations disagreed in each series. With one unit
of tolerance 144 still disagreed on linked jobs and zero on separate
ones. The largest observed difference on linked jobs was two
units for 21 releases and one for 39. These maxima include every
recorded pilot, confirmation, assessment and guard example. Small
changes can propagate through later operations.

|Omit every triple including|Fixed|Switch|Rule|Time ratio of the omitted operation|
|---|---:|---:|---:|---:|
|Composite|21|29|30|0.192|
|Color lookup|19|31|31|0.168|
|Sharpen|19|28|28|0.143|
|Box blur|20|29|29|0.309|
|Resample|27|39|40|0.219|
|Reduce|26|33|34|0.376|

Each row counts the 60 remaining linked mixed trials with exact
assessment support. Time ratios are optimized over prior code on the
omitted trials, changing only this operation. Take the median across
test images, then across trials. The net gain over a fixed action
is positive in all six deletions. The entire advantage over a switch
also disappears on three deletions. These are dependent sensitivity
checks, not separate bodies of data.

### Cost and reproduction

The exact linked and separate decisions charged 6,148 and 6,210
executions, including the full requested confirmation horizon.
Pruned schedules on those tables charged 6,038 and 5,976 versus
5,920 and 5,855 with anchor pruning. The recorded dense workload
was much larger. The 360 trials took 2,211 seconds with a peak
process size of 313 MiB. Each trial used one logical CPU of a shared
host. The machine record pins hashes of decoded pixels, compiled
libraries, adapter and measurement sources. The archive stores
comparisons, orders and durations, with no image content.

Use the first two commands for an offline replay. Remeasurement
requires a dedicated working directory on a trusted disposable
Linux x86-64 host with SSE4.2, Python headers and GCC. For the
original builds we used CPython 3.12.14, GCC 14.2.0 and Pillow
13.0.0 (libjpeg-turbo 3.2.0). Review the source and data terms
in the [manifest](../manifests/imaging.json) before building.
Run --fetch only for the initial download. For a new measurement
choose an available CPU. After interruption use --resume with
the same trial environment.

~~~bash
python scripts/imaging_study.py --out results/imaging --verify
python scripts/wide_study.py --source imaging --out results/wide --verify
python -m pip install Pillow==13.0.0
python scripts/imaging_runtime.py --fetch
taskset -c 0 python scripts/imaging_trial.py
python scripts/imaging_study.py
~~~

[Machine, timings and decisions](../results/imaging) ·
[Trial code](../scripts/imaging_trial.py) ·
[Comparison](../scripts/imaging_study.py)
