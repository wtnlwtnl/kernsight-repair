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
