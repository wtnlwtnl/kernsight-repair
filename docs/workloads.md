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

