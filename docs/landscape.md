# External check on an independent configuration collection

This check follows the [first collection](workloads.md) and the
[nested claim design](grades.md). We reviewed title, methods, workload
selection, reported results and data availability of Huang, Mao and Li
at [ISSTA 2025](https://doi.org/10.1145/3728954), including the
[author manuscript](https://arxiv.org/abs/2412.16888v2) and
[appendix](https://zenodo.org/records/14021213). We have seen raw file
examples, option levels and quality checks. We have not computed
contrasts, run reduction policies or sampled outcomes on this collection.
That paper studies configuration-space structure including local optima
and cross-workload effects. Our study tests a decision about which changes
suffice under an explicit target. System versions and data sources differ
from the first collection. We keep them separate.

## Coverage and validation

Use the three public ZIP files from the [link in the manuscript](https://drive.google.com/drive/folders/1KcmxJLVslIFFuU-Y50MnpaP9VBRfjI8H).
The article refers to 32 workloads. There are 30 CSVs in these files.
The appendix and files also differ in workload names and options. Use
the published file contents, with [archive checksums](../manifests/landscape.json),
and report the actual number of cells and unusable rows. The check cannot
validate the authors' historical runs, trial counts or hardware.

* The LLVM tables contain 20 binary options and a run_time field.
  The file gemm.csv has a leading data column absent from the header.
  Verify its entire zero-based row sequence before ignoring it.
  Leave missing times unknown. Timings of compiled programs are treated
  as costs. Ignore binary size.
* SQLite supplies 18 settings, plus several operations per configuration.
  Use the fillseq column for sequential asynchronous insert cost, under
  the interpretation of the SQLite benchmark's time per operation. Given
  the absence of units in the CSV, also give results with its direction
  reversed. Keep SQLITE_SECURE_DELETE fixed.
* Apache supplies 15 settings and 5 metric headers, but 25 values in
  the inspected rows. Require five intermediate zero fields before
  aligning the rightmost five values to the headers. Use reciprocal
  Request_per_second as a cost proxy. Require positive throughput and
  check consistency with both reported time-per-request fields. Their
  products with throughput must approximate respectively 1000 times the
  named concurrency and 1000, allowing one percent plus half of a
  millisecond field's last decimal place (0.0005 ms). Ignore memory.
  Keep AcceptFilter fixed. Report results on this inferred schema
  separately. Never pool them with the unambiguous tables to qualify an
  interpretation of raw execution time.
* Enumerate settings using the observed levels of each column and
  mixed-radix encoding. Use no assumed row-order alignment. Require
  exactly one identifiable entry per configuration and workload,
  strictly positive decimals encoded exactly at six decimal places,
  and known grid options. Reject measurements with an unrecognized
  layout, missing data or repeated identifiers. Report all exclusions.
  A missing vertex makes its entire comparison ineligible. Do not infer
  the missing value from its neighbors. No table includes a functional
  oracle. All results concern the timing objective only.

## Fixed test

Draw 4,096 proposed orientations per system and dimension in {2, 3, 6, 8}
using a dedicated deterministic generator for each pair. Use the UTF-8
seed string `layout-52781:<system>:<dimension>` with Python's Random.
Generate each installed value independently and uniformly on its
observed levels. Choose a subset of eligible columns uniformly, sorting
by original column index. For each selected column draw uniformly from
the alternative values. The opposite corner is the reference. Keep all
proposals with replacement. Never draw extras to compensate for missing
evidence. Retain only complete faces for analysis. Report counts through
the selection process, duplicate orientations and any empty stratum.
Use all named workloads in each system. Keep the same relative and
workload-specific absolute limits as in [the first study](workloads.md).
These are retrospective, constructed release contrasts. No inference
of an actual deployment, alarm, cause or safe configuration is possible.

### Comparison to a classical reduction algorithm

We reimplement the divide-and-test search ddmin from
[Zeller and Hildebrandt, TSE 2002](https://doi.org/10.1109/32.988498).
The input consists of the changes back to the reference. The failure
predicate in their presentation is replaced here by attaining the target
on a strict majority of the finite workload table. Use a **perfect**
predicate from all published workload cells. This comparison isolates
the search objective. We do not cost one query as one timing block.
Include the initial full-set query and cache repeated actions.
Empty is always known to miss.

Start with two near-equal contiguous parts in column order. Test each
part first, reducing to the first hit and restarting with two parts.
Otherwise test complements, reducing on a hit and decreasing granularity
by one to a minimum of two. When neither works, double the number of
parts up to the number of remaining settings. Stop on a singleton or
exhaustion. Compare with deleting one member in turn and restarting at
the first successful removal. Repeat with reversed column priority.
Both methods start only on a successful full reversal. Compare to the
first qualifying subset in increasing cardinality, breaking ties by
column order. This last method also finds solutions when the full
reversal misses. Report the cases lost by assuming a qualifying full
set. Never count those as failures of ddmin's guarantee.

Enumerate the complete set family separately. Check each returned set
for the guaranteed one-deletion condition, strict-subset minimality,
and minimum cardinality. Count the last two errors separately. A
different singleton may be feasible without lying inside the chosen
set. Check ordered searches at d=6 and 8 where that distinction can
be material, and d=2 and 3 as small controls. Report oracle costs.
Also give a sensitivity analysis at 10% and 30% gains. Do not treat
repeated settings or workloads as independent programs.

### Limited claims and external transfer

At d=2 and 3 and a 20% margin, apply the [exact workload model](grades.md)
with all 13-block and size-dependent alternatives unchanged. Use uniform
independent draws over the named workloads. This exercise estimates
performance of the stated decision rule for the finite distribution
only. The full-table search receives information unavailable under this
sampling model. The two experiments must not be ranked as competitors.
Present per-system conditional and unconditional outcomes with their own
denominators. Do not change action priorities, horizons or tie handling
using this collection.

For offline review preserve the derived hit indicators, row-count audit
and experiment recipe. The experiment does not redistribute source CSVs,
raw measurements, compiled programs or any workload files. An independent
source check can regenerate all indicators from the full archives. The
download, decompression, status audit and all calculations use a CPU.


### A data-quality sensitivity identified during loading

Before drawing any orientations we found that only 1,277,247 of
5,667,193 rows in 250_250_result.csv met the predeclared checks.
For instance, the products of the first four reported throughput values
with the first latency column imply concurrency about 200. The analogous
values in every other file are consistent with its name. This pattern
could be due to a file construction or measurement issue. We cannot infer
the reason. Keep all eight files in the primary Apache analysis and
repeat the same proposals omitting the entire 250_250 file as a
sensitivity check. No inferred replacement measurements or labels.
