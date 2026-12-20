# Ten operations controlled by shared settings

## Why examine a published table again?

In three-stage jobs a rule about one deadline could often match a
full policy. It is plausible that reverting a single setting affects
several different operations, each with a separate performance goal.
To test that premise, take the SQLite tables accompanying Huang, Mao
and Li, [ISSTA 2025](https://doi.org/10.1145/3728954), previously used
for a [single column](landscape.md). We have seen the results of
that study, the other historical and database studies including the
three new [comparators](policy-controls.md), column headers and
examples of the raw data. We have no results for this multi-operation
analysis. Polars and Sakila are still running. This is a secondary
analysis of configuration contrasts in a public table. There are no
measured deployments or semantic checks in this analysis.

## Fixed design

Use the first ten cost measurements, from fillseq through readseq.
These are the two sequential and random fill groups (ordinary, sync,
batch), two overwrite modes and two reads. This excludes the special
100K columns, writeseq (zero in the inspected first record), and
all memory measurements. Use the previously fixed 4,096 two-option
and 4,096 three-option draws from the same table and keep the same
locked setting. All 10 named workloads must have one recognized
positive decimal measurement for all ten operations at every corner.
Do not replace incomplete cases. Do not treat zeros as instantaneous.

One observation is the ten operation costs of one named workload.
Sample workload names uniformly and independently with replacement.
Hold all measurements fixed. Interpret the numbers as costs per
operation, subject to the unit ambiguity in the earlier study.
Use the sum as an equal-count index for a job. Require a saving
strictly over 20% versus the installed vertex and a cost at most
1.5 times the opposite vertex on this workload. Each protected
operation must separately be at or below its own 1.5 multiple.
The 1,024 deadline sets hold the same total objective. The timing
contract is a counterfactual aggregation of measurements, not the
wall time of a serial request. Equal counts give slow operations
more say. Check a second aggregation giving each operation equal
reference cost. For that sensitivity transform each operation to
a millionth of its reference by rounding the positive ratio to
nearest, breaking exact half ties upward. Keep the individual
operation tests on the original decimals.

Compare the fixed, one-switch and boundary proposals under the
[common trial design](policy-controls.md). Use original option
column order for the two or three candidate edits. The index of an
edit has no special relation to the index of an operation. No
detection, plan or historical ranking is available. The tables
supply only the timing events. A workload that occurs twice in
a sample gives two identical votes. Use three pilot draws,
12 of 16 for two edits, and 18 of 26 or 10 of 13 for three candidates
depending on whether the proposal is a singleton or a pair. The
focus here is the nominal numerical goal with all deadlines optional.
Compare stringent complete success to the all-deadline anchor.
Preserve absences of positive claims.

## Ground truth and exact probabilities

For each constructed orientation compute whether some allowed S is
minimal at all deadlines and, separately, whether an eligible S
admits a complete rule using only its subsets. Require **strict**
majorities for every hit and miss probability so a five-five tie
can block an answer. Enumerate all 1,024 assignments. Check whether
any constant or one-gate rule within that S would suffice. Count
orientations and workload draws separately. Preserve the distinction
between settings and operations.

Integrate over every pilot and every fresh confirmation, using
integer counts. For a fixed assignment, express each required
condition as the set of the ten workload names voting for it.
If two conditions have nested voting sets, the smaller implies
the larger. Merge duplicates and remove supersets. Count all
sample sequences giving at least k votes to every remaining
condition. The same workload votes simultaneously on the installed,
reverted and subset variants. Do not multiply independent marginal
tail probabilities. Compare enumerated choices and conditions
with the compressed method. Include exact small brute-force tests.

The primary contrast is the change in expected numbers of **true
complete reports** between the boundary rule and a single switch,
in the equal-count analysis for each dimension. Also show losses
as well as gains over different pilots, issued and false reports,
the maximum unconditional false-report probability over orientations,
and the maximum over fixed pilot outcomes. Show the constant policy
and the opportunity under the full table. These probabilities concern
this specified finite population only. The study cannot establish
that a changed setting preserves behavior, that the performance
measurements share units, or that a user would choose this workload
mix. Any advantages over prior single-workload analysis concern
a different use of evidence, not an improvement in the source data.

## Results on the published cells

All 17,694,720 rows had unique option identifiers within their
respective workload. The fixed draws together touched 48,445
distinct configurations. For those configurations every one of
the ten operations was positive and usable on all ten workloads.
The event archive contains only masks for the sampled comparisons.
It does not contain the original table.

### Availability before any trial

|Aggregation|Options|Anchor|Some complete rule|One gate or fixed|Fixed|
|---|---:|---:|---:|---:|---:|
|Equal counts|2|371|111|109|108|
|Equal counts|3|67|48|48|48|
|Equal reference costs|2|285|133|132|131|
|Equal reference costs|3|26|23|23|23|

There are 4,096 draws per row. Each question asks whether there
exists an eligible anchor action of at most two edits with the
indicated property. The columns are nested.

The large first drop has a specific explanation. With valid
outputs and no exact ties, a pair minimal at the all-stage anchor
always admits a complete policy at the original numerical limits.
The pair hits on easier deadlines too. Wherever either singleton
succeeds on a strict majority, select one such singleton. Else
both singletons have strict majorities of misses, so use the pair.
A tie can block the latter argument. At a deadline set where no
singleton qualifies but one hits on exactly five of ten workloads,
the pair lacks the required miss evidence. Conversely that is the
only way to lose a complete mapping for a given eligible pair in
this table. The loss is partly a feature of a small, discrete
workload distribution and the strict evidence criterion. It need
not occur in a larger continuous population.

### Sampling from the finite distribution

Entries give expected counts, first true then false complete
reports, summing over the 4,096 draws. Round only at display.

|Aggregation|Options|Fixed|One switch|Boundary|
|---|---:|---:|---:|---:|
|Equal counts|2|9.688 / 1.790|8.181 / 1.425|8.170 / 1.422|
|Equal counts|3|12.940 / 1.186|12.902 / 1.172|12.902 / 1.171|
|Equal reference costs|2|9.810 / 2.079|7.903 / 1.672|7.894 / 1.664|
|Equal reference costs|3|4.523 / 0.532|4.458 / 0.520|4.458 / 0.522|

* On two-option equal-count jobs the boundary rule had 0.000028
  expected true reports that a single switch missed, and lost
  0.010347. Both expectations were zero on three-option jobs.
  The corresponding two-option normalized results were 0.001092
  and 0.009826. Thus expressiveness gave no aggregate advantage
  here. Selecting a nonconstant rule in a three-draw pilot can
  lose a true fixed solution. The fixed procedure has the most
  true reports and also more false reports.
* The worst unconditional false-report probabilities across
  equal-count orientations were 3.733%, 2.052% and 2.052% for
  the two-option row, and 2.356% for all three procedures for
  three options. Across both aggregations and all policies
  the maxima conditional on a pilot were 3.841% for two options
  and 4.615% for three. These bounds do not address the share
  of errors among returned answers. For example the two-option
  equal-count boundary totals imply about 14.8% errors among
  reports if orientations are sampled uniformly.
* The denominators for an orientation are 10^3 for pilot events,
  10^16 or 10^26 for conditional confirmation and 10^19 or 10^29
  for joint events. A shorter confirmation is padded by arbitrary
  unused draws. This changes no probabilities. In the compressed
  records the fields ending in maximum have the conditional
  denominator. Proposal counts, changed rules and fields ending
  in pilot_true have the pilot denominator. The other counts
  have the joint denominator. Missing fields count as zero.

### Reproduction

The [archive](../results/operations/) includes checksums, exclusions,
event masks, integer counts and aggregate summaries. The [counting
code](../kernsight/workload_rules.py) groups identical workload
columns for the pilot. In confirmation, each distinct pattern of
missed votes increments the appropriate counters. A sequence with
more than n−k misses on any condition cannot succeed. Interleave any
remaining perfect observations by their binomial count. For each
realized assignment compare the minimal sets of voters obtained
by explicit enumeration and by the boundary calculation. Use the
intersection of the two procedures' events when counting discordant
correct returns on the same draws.

A second implementation of the recurrence using packed counters
reproduced every integer outcome of the initial recursive version.
On a single CPU the initial enumeration took 262 seconds, the
optimized full verification 112 seconds. The independent source
read verified the masks again. These computations need no original
system build.

~~~bash
python -m pytest tests/test_workload_rules.py
python scripts/operation_study.py --out results/operations --verify
# Optional. Obtain SQLite.zip from the authors as described in landscape.md.
python scripts/operation_data.py --data data/landscape --out results/operations --verify-source
~~~
