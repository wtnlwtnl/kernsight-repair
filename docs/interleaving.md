# Separate input identity from measurement position

## Why another experiment?

One [retrospective model check](split-audit.md) flagged a native
pipeline after a correction across 2,088 opportunities. The second
stage of case 27 was well within its limit on all 26 inputs in a
dense confirmation, but had only 98 successes on 200 subsequent
test inputs. We inspected that trace and its neighboring periods.
There were four conflicts among the 65 mixed deployments with
proposals. Different images appeared in different time periods,
so that inspection does not separate their effects.

We have seen the input identities, verdicts, absolute thresholds,
libraries and earlier timelines. No new timing for the following
design has taken place. This is a new measurement campaign on
the **same** applications, proposals, photos and absolute limits.
It is not a replication on new code or independent training data.

## Units and interventions

Use all 65 post-pilot proposals of the mixed linked settings from
[the selective study](physical.md). No additional selection. Keep
the existing edit mapping, reference, caps and validity checks.
Use the fully measured Required panel with every necessary binding
in every matched row, retaining the byte checks after each kernel.
Take its original n confirmation photographs (13 or 26), and the
200 distinct later assessment photographs. The original timing
values play no part. Historical membership means *which photos*
formed each original group. The images' previous order is discarded.

For each deployment draw one random order of all n + 200 photos.
Draw a new random binding order for each photo, and keep it the
same everywhere that photo is measured in this deployment. Draw
an independent uniform reference partition designating n of these
same photos as a second possible short set. Keep this partition
throughout the deployment. Use seed 2750026 with separate specified
streams for the case order, both permutations, version priorities
and the reference partition.

Four periods, each executed in a separate pass within the case.

* **Historical first**. Move the original n short photos to the
  front, preserving order inside the two groups.
* **Random first**. Instead move the n reference photos to the
  front, preserving order inside their two groups.
* **Mixed**. Use the base permutation as is.
* **Repeat**. Use the exact same order as Mixed again for a
  background comparison.

Assign all four uniformly to the period positions independently
by case. There are no content changes, extra binding switches
per row or changes in amount of work between periods. There
can be changes in neighboring inputs, cache state or carryover.
Compute outcomes using historical group labels on Historical
first, Mixed and Repeat, and using reference labels on Random
first, Mixed and Repeat. The labels are never shown to the kernels.

Probe the same fixed **additional** image on all required bindings,
in increasing mask order, before every group of eight measured rows
(including the first). Use ID 250, from the earlier BSDS300 test
partition, disjoint from the n + 200 in every case. Keep probe
times separate. Repeat the four original behavioral guards outside
the timer once per case, before the four periods. Run on a single
logical CPU. Record monotonic kernel wall time as before and the
elapsed wall and thread CPU time for each complete call of the
block function, which includes allocation and result comparison.
Do not subtract time lost to scheduling from kernel durations.
Check the source, photo and build fingerprints and every measured
position. Keep failed alternative behavior. Stop if the control,
archive or build is corrupt. Incomplete cases after an interruption
can be repeated as a whole. Keep completed cases and the same
environment and schedule.

## Primary question

**Does mixing the original two groups reduce the largest difference
in vote rates between those groups?** For each required condition b
on each choice of deadline subset, use the same nominal vote as in
the paper. Hits must have valid outputs, meet all applicable limits
and exceed the required saving. A miss is a valid failure of timing
for a nonempty proper subset. All arms draw from the same requests.
Compute the maximum of

    | hits_b(short) / n − hits_b(long) / 200 |

where hits_b means the number of votes in favor, including when the
required vote is a miss. Score every one of the preselected cases
even on a behavioral veto. Compare this maximum in Historical first
minus Mixed using the historical groups. Report the mean and test
the sum. Multiply by 2600 to obtain integer differences. Conditional
on all other assignments and the two occupied positions in each
case, their labels are independent fair flips. Under the sharp null
that these swaps change no relevant outcome, including through
carryover, compute the exact two-sided probability at 5% by
convolving the two signs of each observed difference. Include ties.
One primary comparison. All other results are descriptive. Do not
use new outcomes to select a different primary endpoint or retain
a repair.

## What the other periods can tell us

* How different are Mixed and Repeat on the exact same photos
  and in the same order? What happens to the comparison under an
  independent random grouping of photos?
* Within a Mixed period, membership of the n-row reference set
  is independent of the input permutation. Also compare the
  original groups and reference groups using exactly the same
  observations. Random first can occur earlier and cause
  carryover, so we do not assume independence of this membership
  from actual measured outcomes.
* How often does the ordinary 10/13 or 18/26 check pass but
  the later 101/200 reference fail, with all behavioral vetoes?
  For Mixed and Repeat, the second group is held by membership,
  irrespective of chronology. Include the opposite disagreement.
* Report case 27 even if nothing unusual recurs. Describe transitions
  of the fixed-image timings alongside the original heterogeneous
  measurements. Across all cases compare fixed-image variability
  within a period with the changes across periods. Keep maxima,
  order, absolute and paired relative criteria available.
* The fixed probe helps observe context during **these** runs.
  It cannot prove which part of the machine caused a particular
  earlier measurement or whether the 2024 source change was
  generally good. Interleaving here is a diagnostic. In an actual
  deployment later tasks may be unknowable at confirmation time.
  It cannot be used to see assessment data, repair a bad pilot or
  give a guarantee under arbitrary temporal dependence.

## Results

The 65 cases completed. There were 32 one-edit nominations and
33 two-edit nominations. The four periods contain 57,044 voting
rows and 7,276 separate probes. The 192,000 calls include
21,680 on probes. The 784 behavioral guards are additional.
No outputs were invalid in this experiment.

For the primary comparison the mean maximum vote gap declined
by 2.9095 percentage points. It was smaller in 38 cases, the same
in one and larger in 26. The median paired change was 0.8462 points.
The signed sum was 4,917 scaled units. The absolute tail contains
918,634,224,483,785,720 of 36,893,488,147,419,103,232 assignments,
giving p = 0.0248996. This is a result for one sharp null and one
fixed roster. Changes go both ways.

|Labels|Order|Mean gap (pp)|Both checks|Short only|Long only|Neither|
|---|---|---:|---:|---:|---:|---:|
|Original|Historical first|9.28|52|0|3|10|
|Original|Mixed|6.37|52|0|2|11|
|Original|Repeat|6.04|50|0|5|10|
|Reference|Random first|9.30|52|0|2|11|
|Reference|Mixed|6.80|51|0|3|11|
|Reference|Repeat|6.02|50|0|5|10|

The same 48 rules passed both checks in Historical first and
Mixed. Four passed only in each. Repeating the identical mixed
schedule changed the maximum gap by 5.21 points in absolute value
on average, compared with 6.86 in the primary comparison. A smaller
gap need not bring more confirmed, supported rules.

### Case 27

These are the blur measurements on the selected version with
the original labels, in physical order. The limit was 1.85308425 ms.
The probe photo was the same on every call.

|Period|Original short|Other|Probe|Probe minimum to maximum (ms)|
|---|---:|---:|---:|---:|
|Random first|5/26|31/200|5/29|1.230–2.240|
|Historical first|1/26|37/200|3/29|1.241–2.296|
|Repeat|7/26|38/200|1/29|1.515–3.795|
|Mixed|5/26|48/200|5/29|1.315–2.341|

The earlier result of 26/26 versus 98/200 did not recur. The
short and long groups cover the same photos as in the earlier
measurements. Which photos belong to a group is insufficient to
explain the change. The fixed-photo observations also vary within
a period. Across the 260 periods the median ratio of the 90th to
the 10th percentile of **total** probe times on the nominated
action was 1.438. It exceeded 1.5 in 86 periods. Across periods
the median ratio of the largest to smallest period median was
1.068 among 65 cases, exceeding 1.5 only twice.

### Reproduction

To check randomized assignments, voting masks and the signed
convolution on archived timings, without recompiling the kernels:

~~~sh
python scripts/interleave_study.py --out results/interleaving --physical results/physical --verify
~~~

For a new run use the [physical experiment](physical.md) data
directory with the BSDS500 release and two historical builds.
The schedule requires its original case records. Keep fresh
measurements in a separate directory.

~~~sh
taskset -c 2 python scripts/interleave_trial.py --base data/imaging
python scripts/interleave_study.py
~~~

The timing process took 879.5 s on one logical CPU and reached
508 MiB of peak process memory on this machine. Other work was
running on different CPUs. Processing times can change under a
shared CPU quota or a different workload. A complete row includes
work outside the kernel clocks.

