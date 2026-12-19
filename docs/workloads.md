# When is a smaller action sufficient across workloads?

## An independent collection of performance tables

This protocol fixes the assessment before computing any time contrasts
in this collection. It follows the design of the mixed-release and pipeline
experiments, and the Django and framework-test results. We have checked
the original research paper, the repository, sample data and example
durations, schemas, duplicates, missing values, positivity and counts of
complete configuration combinations. We have seen progress lines from
the mixed releases, without computing aggregate outcomes. We will not
change any of those earlier decisions.

Mühlbauer, Sattler, Kaltenecker, Dorn, Apel and Siegmund,
[ICSE 2023](https://doi.org/10.1109/ICSE48619.2023.00176),
measured configurable software on multiple workloads. Their study
investigates the workload dependence of performance models and effects
of options. We ask what these effects imply for a decision about
**how much to revert**. Use all nine systems from their
[companion](https://github.com/AI-4-SE/workload_coverage_companion/tree/78d3b69514aa7e1a34ef20d939952fadf70541b8).
The [archive](https://doi.org/10.5281/zenodo.7504284) and
[repository license](https://github.com/AI-4-SE/workload_coverage_companion/blob/78d3b69514aa7e1a34ef20d939952fadf70541b8/LICENCSE.md)
specify CC BY-SA 4.0. The derived tables and their summaries in
`results/workloads/` carry the [same license](https://creativecommons.org/licenses/by-sa/4.0/).
Record the source, transformations and credit alongside them. Pin both CSVs
per system in the [manifest](../manifests/workloads.json).

The published values are medians over five repetitions except for H2.
Reanalysis cannot replace execution or quantify run-to-run noise. A change
of configuration need not preserve quality, format or even the task.
There is no claim that any of these configurations is a functional fix.
No system is executed, no deployment or source revision is inferred,
and no security, output or format tradeoff is recommended.

## Reconstruct complete comparisons

Use time where provided and reciprocal throughput for H2. The latter
is a work-normalized cost proxy. Report H2 separately. Each row is
keyed by configuration ID and workload. Keep exact input decimals.
For identical option vectors with multiple IDs take the median cost
for each workload over all these IDs. The CSV does not say if all
duplicates are true replications. Also report results excluding every
comparison with a duplicate vector. Use all workloads in each system.

Choose a dimension only when a column has exactly two observed values.
Freeze all other columns. Keep integrity and permission options fixed,
including encryption and integrityCheck in lrzip, checksum in kanzi,
CRC in jump3r, crc32, crc64, sha256 and none in xz, and anyScriptOrigin,
onload and validate in Batik. Enumerate every complete distinct binary
subcube of dimension d from 2 to the largest available, using original
option column order. For each cube take **every** vertex as installed
and the opposite vertex as reference. In that oriented comparison each
switch moves one option toward its reference value. No interpolation,
surrogate estimates or imputation. Changes here are constructed contrasts.
No performance-based choice of systems, workloads or comparisons.
Batik has no eligible square under these rules. Report it in the census.
The companion has 191 lrzip and 1,010 Z3 identifiers, slightly different
from the paper's table. Use the files.

### Complete-population endpoints

Let each of the system's named workloads be equally probable. This
defines a finite population. A set S meets the workload-specific target
when its cost is strictly below 80% of the installed cost and no greater
than 1.5 times the reference cost for **that same workload**. Like the
preceding paired experiment, success means a strict majority, minimality
requires that no nonempty proper subset succeeds, and a joint witness
requires a target hit with all smaller nonempty subsets missing on the
same workload. Here all timing cells are present. The workload-specific
reference avoids comparing raw costs of unrelated tasks. The absence
of a correctness oracle makes the assessment timing only.

1. Count comparisons admitting a minimal singleton or pair. Count
   minimal pairs lacking majority joint support. Report separately
   whether a proper subset hits on exactly half of workloads and
   whether **all** marginal conditions have strict majority support.
   The latter isolates differences that cannot be explained by ties.
2. Count complete reversions meeting the target on a majority. Check
   those one-deletion minimal (no immediate predecessor meets it on
   a majority) against all proper subsets. For d at least 3, count how
   often deleting several settings leads to a smaller qualifying set
   missed by the immediate checks. Also count the corresponding
   discrepancy separately for individual workloads. At d=2 these
   discrepancies must be zero. Enumerating smaller sets may require
   many more measurements. Do not label this as a published algorithm.
3. Repeat with 10% and 30% thresholds, and separately with the absolute
   cost cap disabled at 20%. Keep the primary condition unchanged.
   Present the full distribution by system and dimension.
   Comparisons reuse cells, options and workloads. No row-level
   significance tests or interpretation as independent projects.

### What would a limited pilot do?

For d=2 and 3 evaluate the [three-request pilot](pilot.md) without
a detector, a code ranking or fresh machine timings. Assume independent
uniform draws **with replacement** from the finite workload population.
Each draw reveals the corresponding published costs. The selection and
confirmation samples are disjoint draws even if they have the same value.
Order singletons then pairs by column position. Evaluate split, split-pass
and split-separate as specified earlier. No functional checks are possible.

Use the **exact** selection distribution, summing the probabilities
of all ordered pilot triples. Given each nomination, compute the probability
of admission on 13 fresh draws. For joint support and pass alone use
the binomial tail. For separate conditions use their joint distribution
on the same draw, propagating the counts of failures of each condition
and absorbing at the fourth failure of any condition. Do not multiply
marginal powers. Check the probability of confirming any selected
low-support joint claim against 378/8192 under these assumptions.

Report the expected proportions of decisions that are minimal, excessive,
insufficient, and the probability of abstention. Also give the corresponding
expected number of required executions with exact early rejection,
and the fractions conditional on a bounded timing opportunity. Compute
each system separately and give equal-system summaries. Keep 2D and 3D
separate. Swap the option priority in a sensitivity analysis. These
expectations can be fractional. They describe an explicitly specified
sampling model over an external table and do not add a single observed
trigger, functional test, or independent trial to any other experiment.


## Observed comparison structure

[Archived tables and attribution](../results/workloads/README.md).
The source contains 248,700 costs for 25,258 configuration IDs. There are
17,556 distinct option vectors. The table below counts an oriented
comparison for each installed corner on each complete face. One face with
three dimensions contributes eight orientations.

|System|Oriented comparisons|Single or pair available|Minimal pair instances|Joint majority pairs|One-deletion minimal full sets, d ≥ 3|Of these, unnecessarily large|
|---|---:|---:|---:|---:|---:|---:|
|Batik|0|0|0|0|0|0|
|dconvert|199,348|880|880|0|338|103|
|H2|7,728|15|6|0|0|0|
|jump3r|300|121|25|22|0|0|
|kanzi|220|89|22|15|0|0|
|lrzip|1,144|654|169|146|20|12|
|x264|7,096|1,501|258|219|34|10|
|xz|164|31|4|0|0|0|
|Z3|14,684|1,897|970|27|42|1|
|Total|230,684|5,188|2,334|429|434|126|

Among the 2,334 minimal pairs, 639 had a singleton at exactly one half.
Another 1,266 lacked a joint majority despite strict majorities on each
condition considered separately. This is a substantial cost of asking
for joint evidence in a heterogeneous workload population. A majority
of workloads can benefit from a pair, a different majority can reject A
and a third can reject B. Only 429 pairs met the stronger property.
A user interested solely in marginal majorities should prefer the
separate conditions when the extra evidence is affordable.

Of the 126 failures of the immediate deletion criterion, 103 came from
dconvert, which contributed most of the larger cubes. Excluding that
project leaves 23/96. Excluding comparisons with any duplicate vector
across all projects leaves 13/65. Among 3,913 individual workload cases
with an immediately minimal full set at d ≥ 3, 1,567 had a qualifying
smaller set. See the table and denominator check below.

|Rule|All oriented comparisons|Immediate full minima, d ≥ 3|Overlarge among these|Joint / minimal pairs|
|---|---:|---:|---:|---:|
|20%|230,684|434|126|429 / 2,334|
|Unique configurations only|27,144|65|13|208 / 1,200|
|10%|230,684|1,418|543|657 / 23,713|
|30%|230,684|78|12|708 / 916|
|No reference cap|230,684|398|121|368 / 2,053|

### One checkable counterexample

In lrzip the first recorded 3D counterexample concerns nice (A),
multithreading (B) and unlimitedWindowSize (C). All other settings are
the same. Each vertex has a single configuration ID. The installed
setting is 3 and the reference is 154.

|Restored|None|A|B|C|AB|AC|BC|ABC|
|---|---:|---:|---:|---:|---:|---:|---:|---:|
|Source ID|3|40|9|10|141|53|142|154|
|Target hits / 13 workloads|0|0|9|0|4|3|2|12|

All three two-option choices miss the majority target, yet B alone passes.
The complete table shows that one-deletion minimality does not imply
inclusion minimality. The ddmin search checks additional candidates
and finds B on this example in the original column order.
The settings may encode different costs on another machine. This example
makes no statement about the causal mechanism inside lrzip.

### Exact decision distributions

These are percentages of oriented contrasts **with at least one timing
opportunity of size one or two**, averaged equally across the eligible
systems. For each contrast, the distribution integrates over all workload
draws. Low joint support is a property of an action's true workload
frequency in this table. It overlaps the other outcome columns.

|d / systems|Rule|Minimal %|Excess %|Insufficient %|Abstain %|Low joint support, accepted %|Mean executions|
|---|---|---:|---:|---:|---:|---:|---:|
|2 / 8|Pass|47.305|0.71671|0.299|51.679|3.026|30.36|
|2 / 8|Separate|44.356|0.00173|0.295|55.348|0.450|32.52|
|2 / 8|Joint|44.054|0.00092|0.295|55.650|0.303|30.83|
|3 / 5|Pass|46.585|0.64628|0.363|52.406|2.381|39.03|
|3 / 5|Separate|45.144|0.00590|0.344|54.506|0.518|41.33|
|3 / 5|Joint|44.696|0.00122|0.344|54.960|0.353|39.26|

Reversing priority takes 3D minimal decisions from 44.70% to 45.75%
for joint, and from 46.58% to 47.72% for pass. Unconditional summaries,
per-system denominators and removal of all duplicate-vector contrasts
are in [the full results](../results/workloads/workloads.json).
Differences here cannot establish the best operating point. At equal
weight for one missed minimal decision and one excessive action,
the reduction in excess does not offset all forgone minimal decisions.

### Arithmetic checks

For each oriented contrast compare integer ranks to exact rational
cutoffs for each named workload. Pack hit flags into bits. Count the
conjunction by masking out every singleton hit for the pair. For cost,
a surviving prefix of length t has n raised to 13 minus t completions.
Sum these counts for t from 0 to 12. Multiply by the number of arms
per block. All paths reaching a rejection contribute the measurement
that caused it. Divide policy totals only after integrating over the
three pilot and thirteen confirmation draws. An outcome for a given
orientation uses denominator n raised to 16. [Tests](../tests/test_finite.py)
compare against explicit enumerations, the public pilot code and
independent subset searches through dimension seven.

The workload denominator for one-deletion checks is obtained by summing
the number of eligible workload cells over dimensions 3 through 7.
The 5,304 cells at dimension 2 cannot have a nonempty proper subset
smaller than an immediate predecessor.
