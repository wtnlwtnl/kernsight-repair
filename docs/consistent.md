# Do the same deployments yield the same advice?

This audit follows the results for [the three historical routine
runs](replication.md) and the [first native image study](imaging.md).
We know headline totals, the example rules, the original image
omission counts and the sensitivity of the direct stage threshold
comparator. The [physical image comparison](physical.md) is running.
We have not tallied the matches below. This is a secondary diagnostic
with no changes to any decision.

## Matching and outcomes

Each series has all six mixed orientations of every triple.
Identify an episode by the unordered set of source changes and
the unordered subset of historical optimizations removed. Remap
every deadline bit and proposed edit to the same source order
before comparing. Exclude no mixed episodes even in the absence
of a timely alarm. Verify all triples, all orientations and all
episode identifiers. Controls are outside this question.

Compare the supported sets of complete nominal claims from the
fixed policy, one switch and the conditional rule. Also compare
the actual mapping from each of the eight deadline sets to an
action. A pair selected in both runs does not guarantee matching
responses on simpler jobs. Separately compare which sets require
both edits, irrespective of the single-edit priority. Compare
first with repeat, first with one call, and all three together.
Do not claim a replication of the exact same measured inputs,
orders or load shares. Compare linked images with the same settings
in the fresh physical study once available. The assessment images
differ, and absence of a decision may reflect any part of the
pipeline. An overlap requires support on each study's own test
panel, at the nominal thresholds.

For each series also report the range of the net gain over fixed
and over switch when omitting one underlying change at a time.
For the eight routine changes, take every four-change subcollection,
and separately compare the two halves of every disjoint partition
into four changes each. Each half has 24 deployments. Give the
number of positive, zero and negative gains and how often both
halves are positive. These overlapping views are diagnostics of
concentration in a finite design. They do not yield sampling errors,
independent replications, tests of equivalence or evidence about
the fraction of all software projects that would benefit.

## Results

The matching program checks 336 distinct mixed orientations per
routine run and 120 per image run. An orientation identifies three
historical switches and which optimizations were removed. It does
not identify a common input, alarm or set of timing observations.

|Series compared under the rule|Supported by all named series|Same action for every deadline choice|Nonconstant in each|Same nonconstant rule|
|---|---:|---:|---:|---:|
|Discovery and repeat|107|106|21|21|
|Discovery and one call|93|89|18|16|
|All three|64|62|10|8|
|Linked images and physical|44|44|11|11|

The 64 deployments in the third row had identical anchor actions.
On two the number of required edits changed with the load profile.
Out of 512 pairs of a deployment and a deadline choice, 506 had
the same action in all three runs. The fixed and one-switch policies
had 54 and 63 supported deployments in common across the three
runs, with identical actions on all choices within these intersections.
The intersection is itself selected. Most deployments do not reach it.

After seeing these overlap counts we also traced which step failed
on remeasurement. Of 156 supported discovery rules, 49 did not recur
in the repeat. Nineteen were lost at detection, six at nomination,
22 at confirmation or veto and two at assessment. In the other
direction 72 did not recur, including 34 at detection. Of the 64
supported image results on BSDS300, 20 were absent in the physical
trial, 11 of those at detection. There were nine new supported
results there. The total of 53 in the physical experiment and
its own repeat concealed six discordant outcomes, with identical
inputs and mappings and new measurements.

### Removing each change

Ranges show the smallest and largest net gain in the number
of supported rules over each comparator when one change and
every deployment that uses it are removed.

|Series|Remaining|Over fixed|Over switch|
|---|---:|---:|---:|
|Discovery|210|22 to 31|−3 to 2|
|Repeat|210|25 to 41|3 to 10|
|One call|210|23 to 34|−1 to 1|
|Linked images|60|8 to 13|0 to 1|
|Physical|60|7 to 13|1 to 5|

### Disjoint halves

Each of the 70 four-edit sets has 24 deployments. Entries count
subcollections by the sign of the net gain, followed by how often
both halves of a partition gained. The latter denominator is 35.

|Series|Comparator|Positive|Zero|Negative|Both positive|
|---|---|---:|---:|---:|---:|
|Discovery|Fixed|65|5|0|30|
|Repeat|Fixed|65|5|0|30|
|One call|Fixed|67|3|0|32|
|Discovery|Switch|13|41|16|0|
|Repeat|Switch|33|35|2|6|
|One call|Switch|5|60|5|0|

The gain over the fixed action often survives in disjoint sets
of routines. The gain over the one-deadline heuristic is much
less consistent. The supported cases in a half may still share
a language, libraries, experimental design and measurement host.
These checks cannot establish transfer to new projects.

[Counts and differing assignments](../results/consistency.json) ·
[Matching code](../scripts/consistency.py) ·
[Permutation checks](../tests/test_consistency.py)

~~~bash
python scripts/consistency.py --verify
~~~
