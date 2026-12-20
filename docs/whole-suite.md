# Two rollback sites and fifteen deadlines

The [individual collections](engine-change.md) test a documented
Polars migration by query. Two functions that execute entire reports
are another credible unit of maintenance. The upstream H2O.ai
benchmark lists the group-by questions in one script and the join
questions in another. Let one call site handle all ten aggregations
and another handle all five joins. Pinning either site to the old
engine keeps the new package. A site is a bundle, an individual
deadline belongs to a query. Site count and deadline count need
not be the same. In particular a rule can now depend on several
deadlines without involving more edits.

We have seen the historical, linked, Chinook, DuckDB and published
ten-operation results, the Polars version guide, preflight matches
and the progress counters and elapsed time of both running studies.
We have not inspected any Polars or Sakila decisions, assessments,
query timings or summaries. In the published measurements the fixed
action outperformed the full rule on the expected number of true
returns. One switch was already competitive on small jobs. We specify
this extension before seeing whether the new workloads have any
nonconstant returns. It is an internal prospective protocol on the
same releases and task definitions. It adds a decision granularity
and a physical test at 32,768 deadline choices. It adds no independent
project or real user request for this decision.

## Design

Use all fifteen tasks at once in the listed order, on one shared
immutable batch, no down-selection. Use the same data generators,
oracle, boundary probes, output checks, single-core controller and
documented default as before. Run from 1.44.2 to 2.0.0 on 8,192
rows as the main contrast. Cross releases 2.0.0 and 2.2.0 with
8,192 and 65,536 rows. Each of the four cells has 16 repetitions
and four shams using the destination release throughout. Shuffle
all 80 episodes with seed 4892011. Count repetitions separately
within each cell to describe stability. Never treat them as
independent bugs or generalize a p-value to other projects.

Use disjoint input tickets for each case and phase, with the same
three warmups, hidden change uniformly at 20 to 28, first sixteen
reference, post-change horizon twelve and first two-high alarm.
Sum each site's signed projected contributions from its own queries
and break ties by site order. Keep the all-stage target, 20% saving,
1.5 ceilings and majority service fraction. In each episode measure
the full two-site table on 19 matched requests (3 pilot + 16
confirmation) and separately on 64 assessment requests. Use a new
uniformly random permutation on every request. Assess the four
boundary inputs on all four versions. All measurements use the
destination package after the switch. Eligibility for decisions
still requires a timely first alarm. Separate dense opportunities
on all jobs, even those with no alarm. All analyses charge 12 pilot
and at most 64 confirmation executions. Every job execution has
15 timed collections. Count those separately.

## Contrasts

Use 12 out of 16 in confirmation, 33 out of 64 on assessment,
separately per condition. Count supported complete rules as the
primary outcome. The primary contrast is the full rule versus
the [one-switch comparator](policy-controls.md) on the same
matched data. In addition compare constant, full enumeration
over the three actions, and the following two alternatives.

* **Independent deadlines**. For each singleton with valid pilot
  outputs and at least two job hits, give it the set of individual
  deadlines each met together with the job at least twice. Use the
  first such singleton in rank order whose set contains every
  requested deadline. Use the original nominee otherwise. Freeze
  the nominee at the all-deadline goal even in case of conflicting
  labels. A majority for each deadline is not necessarily a
  majority for the deadlines jointly.
* **Site ownership**. For the same job-eligible singletons, give
  each the set of deadlines of its own site. Use the first fitting
  label or the original nominee. This baseline knows which queries
  are touched by each edit. It need not hold if a fast query is
  needlessly included in a slow group or site times interact.

These competitors always start with the original pilot nominee.
With a singleton nominee keep it throughout. For every candidate
mapping test all its assertions jointly. Check every choice
directly with exact integer arithmetic and a fast subset sum over
the recorded hit histograms. Use this as an independent oracle for
the compact computation, including the returned endpoint and the
first unsupported radius. Give both procedures identical votes.
Also report pilot diversity, held eligibility, execution costs,
the number of masks with a supported simpler action and decisions
at five points. Counting all 32,768 answers to one release as
separate observations would exaggerate the amount of data.

As a diagnostic, even on early or absent alarms run the same pilot
replay as if the release were announced externally, using the two
first installed observations to rank. Do not use it to repair the
primary results. Compare computational cost of evaluating all
mapped hits and misses at the original numbers by bitset boundaries
and by array enumeration. Include the masks and vote calculation
but exclude I/O and package execution. Use one CPU, warm both,
alternate order over seven repetitions and report median latency.
The optimized version returns a compact answer. The enumerator
produces a truth value at every choice. An array is useful when a
developer explicitly needs the expanded table.

## Results

All 80 trials completed, with no observed output losses. A pilot
choice is one accepted at the original all-stage thresholds. The last
column ignores the trigger and selection and asks whether some
supported action existed at every assignment on assessment. It may
use different actions for different assignments.

|Change, batch size|Early|Silent|Timely|Pilot choices|Confirmed anchors|Complete|Available in assessment|
|---|---:|---:|---:|---:|---:|---:|---:|
|2.0.0, 8192|1|2|13|6|1|0|11|
|2.0.0, 65536|1|8|7|0|0|0|0|
|2.2.0, 8192|3|0|13|4|0|0|4|
|2.2.0, 65536|4|8|4|0|0|0|0|

Of ten primary and secondary proposals eight were pairs. No regular
proposal switched actions. The only retained anchor was supported.
No method retained a complete decision. With an external release
marker the six policies still all gave zero. The four groups of four
shams had one, zero, zero and one timely alarms, yielding only one
pilot choice and no confirmed anchors. Three shams in the first group
and one in the third had an apparent action in assessment for every
set of deadlines. This is a reason to distrust uncontrolled readings
of a measurement table as evidence of an actual regression.

The four-version decision and assessment panels require 332 executions
per trial, 26,560 total or 398,400 timed collections, before charging
monitoring. Monitoring and the untimed correctness probes are separate.
The regular decision on the primary group would consume 508 calls on
the full plan or 378 under pruning. The marker diagnostic produced
20 proposals across all groups, including controls. Across these cases,
the median of seven-repeat medians at the nominal thresholds was
0.456 ms for the compact routine and 1.612 ms for the array over
all assignments. Expressing a decision with a few conditions also
changes output size. This comparison includes the same timed inputs
but excludes measuring the actual releases. The difference is small
relative to the 2,324 seconds needed to run the original workload
on one core. Peak individual process RSS was 229 MiB.

[Archive](../results/suite/) · [Controller](../scripts/suite_trial.py) ·
[Comparison](../scripts/suite_study.py) ·
[Independent preparation follow-up](suite-order.md)

~~~bash
python scripts/suite_study.py --out results/suite --verify
# Existing Polars environments as in engine-change.md, for a fresh run
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 taskset -c 3 python scripts/suite_trial.py
taskset -c 3 python scripts/suite_study.py
~~~
