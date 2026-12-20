# Reverting a real default only for queries that need it

## Why this release

The [Polars 2.0 upgrade guide](https://github.com/pola-rs/polars/blob/4d5208aa6e71725ce542d64366d66b5ba4a79b12/docs/source/releases/upgrade/2.md)
documents a change to the lazy execution engine. Collecting with the
default argument now resolves to streaming. The previous default was
in-memory. The guide gives a process-wide setting and an override on an
individual query. It also warns users about output order. For a program
with several reports, when should a developer retain the new default,
pin the old engine for a subset, or pin it for the entire job?

We designed this study after the three routine replays, the first
SQLite tests and the [conditional rule](deadlines.md). We have seen
those datasets' outcomes, including the lack of gains on linked jobs,
and progress but no summaries on DuckDB and Sakila. We reviewed public
reports including [30024](https://github.com/pola-rs/polars/issues/30024),
[29549](https://github.com/pola-rs/polars/issues/29549) and
[30938](https://github.com/pola-rs/polars/issues/30938). They motivate
checking a default change. We deliberately use a separate fixed list
of benchmark questions, keeping even the ones that do not slow down.
We know the release documentation, schemas and wheel availability.
We have not measured any of these Polars tasks or run the engines.

The main test concerns **one real migration**, from Polars 1.44.2
to 2.0.0, across a census of constructed jobs drawn from 15 report
definitions. No historical optimization is reversed to manufacture a
regression. A candidate action pins an individual lazy collection to
the documented in-memory engine while keeping the newer package. All
other queries use the default. Each subset is a real, executable
maintenance alternative. This is not a sample of 455 independent
regression reports. Report counts on the census and show sensitivity
to removing jobs containing any one report. Do not attach sampling
intervals to permutations of a shared query.

## Fixed external task list and adaptations

Use all ten questions in the [H2O.ai database benchmark group-by
workload](https://github.com/h2oai/db-benchmark/blob/c7421051af7530951d16b1505158371aebc0d2c1/polars/groupby-polars.py)
and all five in its [join workload](https://github.com/h2oai/db-benchmark/blob/c7421051af7530951d16b1505158371aebc0d2c1/polars/join-polars.py).
Implement the questions independently with the current lazy API,
including joins so the documented engine selection applies to them.
Adapt input size, cardinalities, encodings and join output for a single
CPU. Use in-memory data and timed collections only. These are derived
workloads and no comparison with published benchmark speeds is intended.

|Key|Question|
|---|---|
|G1|Sum v1 by id1|
|G2|Sum v1 by id1 and id2|
|G3|Sum v1 and mean v3 by id3|
|G4|Means of v1, v2 and v3 by id4|
|G5|Sums of v1, v2 and v3 by id6|
|G6|Median and sample standard deviation of v3 by id4 and id5|
|G7|Maximum v1 minus minimum v2 by id3|
|G8|Largest two v3 values in each id6 group, including ties|
|G9|Squared correlation of v1 and v2 by id2 and id4|
|G10|Sum v3 and count by the six ID columns|
|J1|Small integer dimension, inner|
|J2|Medium integer dimension, inner|
|J3|Medium integer dimension, left|
|J4|Medium string dimension, inner|
|J5|Large integer dimension, inner|

Use random integer category codes for group keys and integer joins,
a string key for the fourth join, integer inputs for v1 and v2, and
exact binary fractions for v3. Keep categorical counts small in G6
and G9 so there are repeated observations. Use dimension tables with
unique keys and gaps. Return a stable source row identifier, v1 and the
lookup value for each join, including missing right values when
applicable. Fresh tokens produce new data. Build all three reports on
one data batch per request and reuse immutable inputs under other
bindings on that request. Discard order where unspecified, preserving
the full multiset of result rows. Keep a deterministic, documented
contract for floating comparisons and invalid correlations. Compare
all rows to independent NumPy calculations outside the timer.
Include four more boundary inputs covering small, duplicate, tied,
low-variation and missing-match cases. Check all templates and
both settings on every version for compatibility before timing and
document any adaptations. Never discard a task because of its speed.

## Fixed schedule

Run with one CPU available to each worker, Polars and numerical
thread counts one, a separate persistent process per version, no
external data, and no engine-affinity environment override. The
controller does not execute arbitrary expressions from issue reports.
Shuffle all episodes using seed 64821197, independently shuffle slots
within jobs, and select shams by taking every fifth combination in
lexicographic enumeration within each group. Include all outcomes.

|Group|Installed package|Rows|Census|Changes|Shams|
|---|---|---:|---|---:|---:|
|Primary|2.0.0|8,192|Every triple|455|91|
|Pairs|2.0.0|8,192|Every pair|105|21|
|Larger|2.0.0|65,536|Every pair|105|21|
|Later|2.2.0|8,192|Every pair|105|21|

For changes use 1.44.2 as the previous release. Shams keep the
installed package throughout. Run three untimed warmups, then 20–28
pre-release observations including the first sixteen used for the
reference and twelve installed observations. The detector sees no
release marker. Use the original combined two-reading test. A
premature or absent first alert loses the opportunity. Rank by
two-reading projected excess. Charge detection separately.

For every timely alarm run the [three-request stage-constrained
pilot and complete rule](deadlines.md) in the installed release.
Physically dispatch every required version of the job, using
uniformly permuted order on matched requests. Do not measure arms
outside the required family during confirmation. No retry or new
proposal on the same release. Require 18 of 26 or 10 of 13 per
condition in three-stage jobs and 12 of 16 for either size on pairs.
Keep the complete fixed horizon, even for failures, at most 73 or
76 timed executions respectively. If timing supports a report,
apply the binding and run the four reserved checks on every
recommended action and the control. Revoke a failed branch and keep
at most the anchor. A failed anchor leaves the default. Record the
final action for every deadline mask. Dispose of the changes after
checking. No irreversible change or mutation of the data is involved.

## Evaluation and comparisons

Assess each job on 64 independent requests with all four or eight
bindings in random order on each input. Require more than half
(33) votes on every condition, no lost output on each recommended
arm and all boundary checks. This full panel is the primary
assessment. At each choice of deadlines also ask how many changes
are actually necessary, testing all nonempty proper subsets.
Report eligibility, strict-majority contradictions, ties and
inconclusive outputs separately. Count retained endpoints and
complete answers through five percentage points of numerical
variation. Keep assessment separate from selection.

The primary outcome is the **difference in the number of releases
with a supported complete answer across every choice of deadlines**
between the frozen conditional rule and holding its original action
fixed for all deadlines. Count the positive and negative discordances
on the same releases. Separate rules depending on one deadline,
other nonconstant rules, and universally valid fixed actions. A
three-edit remedy is outside the pilot's search. Count those losses.
Repeat the adjustment for every mask and the diagnostic of
extrapolating from all and no deadlines without intermediate checks.
These additional replays receive no credit as live returns.

Compare with forcing the old engine on every report. This is an
available migration strategy. Report jobs meeting the overall and
all-stage goals, and jobs where a proper subset also suffices.
Count unneeded overrides. Check whether the highest-ranked query was
sufficient and whether this is a necessary change across the measured
qualifying choices. Also show per-template median times across episodes
and frequencies of local excess. These diagnostics do not identify
one uniquely responsible source line.

For complete live answers on the primary triples, run a second
assessment with just the proposed family, i.e. current plus all
nonempty subsets of S. Use the **same 64 inputs** and restrict the
random order on each input. Randomize which assessment runs first,
independently by episode. Report support in both panels as a paired
sensitivity check. Do not replace the primary assessment. The
experiment changes the panel and lacks isolation of processor cache,
allocation or scheduling effects.

Keep aggregate timings, seeds, relative orders, outputs of the
comparison, initial and final bindings, preflight checks and version
identifiers. Resume after a restart from the last fully written
episode with the exact program and environment. This is a fixed
research protocol saved in version control before measurement.

## Untimed preflight and implementation

The four fixed probe sizes are 1, 7, 33 and 65. Their seeds, the three
additional preflight seeds, group cardinalities and dimension gaps are
in [the generator](../kernsight/engine_inputs.py) and
[runner](../scripts/engine_runtime.py). The independent oracle compares
keys, integer and binary-fraction aggregates, ranks and joins exactly
after reordering. On G3, G4, G6 and G9 it requires exact keys and
uses absolute and relative tolerances of 2e-10 on the value columns.
A missing / undefined numeric value must correspond to another
missing value at the same position. Sample standard deviation needs
two observations, correlation also requires positive variance.
The output includes all ties up to the top-two limit.

On each of the three versions, 15 questions × 7 seeds × 2 policies
gave 210 matches. A repeat with G8's explode explicitly setting
empty_as_null to false gave 210 again on each. This avoids depending
on a changing API default, although no generated group is empty.
These are compatibility runs only. The test suite separately checks
the vectorized oracle against Python grouping and statistics on
small, degenerate and ordinary inputs. A simulated worker exercises
the branch, fallback, no-alarm and corruption paths.

On Linux x86-64, CPython 3.12, from the installed project root, with
the hash-checked environments described below, use a free CPU number
in place of 0 if needed.

~~~bash
mkdir -p runs/polars-env
for v in 1.44.2 2.0.0 2.2.0
do
    dir=runs/polars-env/$v
    python -m venv "$dir"
    python -c "import json;print('\n'.join(k+' --hash=sha256:'+v['sha256'] for k,v in json.load(open('manifests/polars.json')).items() if k.startswith('numpy==') or k.endswith('==$v')))" > "$dir.txt"
    "$dir/bin/python" -m pip install --only-binary :all: --require-hashes -r "$dir.txt"
done
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
taskset -c 0 python scripts/engine_trial.py --preflight
taskset -c 0 python scripts/engine_trial.py
~~~

The worker performs the materializations sequentially, holding all
outputs in each block until its last timing, then compares every
result. No process startup, input generation, planning expression
construction or result validation is timed. Optimization inside
collect is timed. Each episode generates fresh inputs, with independent
input tokens across phases. The four fixed probes are reused.
For offline verification use the archived trials, without Polars.

~~~bash
python scripts/engine_trial.py --out results/engine --verify
~~~
## Observed decisions

Each row counts every intended **changed** job. A / B means A
reports of the specified kind and B also supported on the 64 new
inputs. "Possible" requires an empirically supported choice of at
most two edits at each deadline mask, allowing the choice to
change with the mask. No alarm, pilot, compact rule or independent
confirmation is required for that diagnostic.

|Jobs|N|Early|Silent|Timely|Pilot choice|Anchor|Complete|Possible|
|---|---:|---:|---:|---:|---:|---:|---:|---:|
|Primary|455|55|96|304|172|1 / 1|0 / 0|199|
|Pairs|105|11|22|72|39|3 / 3|1 / 1|61|
|Larger|105|14|80|11|0|0 / 0|0 / 0|2|
|Later|105|8|10|87|67|4 / 4|2 / 2|67|

* There were **no complete primary reports** under either the
  conditional rule or the fixed action. Removing any one task still
  leaves zero. No case qualified for the paired panel sensitivity
  check. Its empty table gives no evidence of agreement. The three
  complete returns in the pair studies were constant. One reached
  five points, without assessment support at that radius. None of
  the 154 shams had an anchor return. Timely alarms on shams were
  12, 0, 4 and 1 in row order. We saw no invalid outputs.
* On the 455 jobs, 314 had some action meeting the all-stage goal
  on a strict majority. The smallest size was one on seven, two
  on 202 and three on 105. Requiring positive misses by each
  subset left 297, including 204 with size one or two. There
  were 34 jobs with a tied candidate. Some jobs have both tied
  and successful candidates. The top-ranked query alone sufficed
  in four. On 208 of 225 triggered jobs with a successful action,
  the top query was in every such action.
* Pinning all three at the all-stage target succeeded on 268 jobs.
  A smaller set succeeded on 163 of them, saving 168 pins across
  those jobs. Without stage deadlines these counts were 280,
  214 and 224. Including three-edit alternatives, 273 jobs had
  a supported action available at every combination of deadlines.
  These are opportunities found in assessment, not live results.
* Of the 199 jobs with at most two edits needed at each mask, 141
  triggered in time and 96 received proposals. On the 172 selected
  jobs, 62 nominees had held support at the anchor and 54 of the
  frozen rules at all masks, **before** requiring confirmation.
  Only one anchor passed confirmation. The pilot chose 57 singletons
  and 115 pairs. We investigate order sensitivity in a
  [separate, randomized study](engine-order.md).

Measurement took 2,016 seconds on one CPU, with peak individual
process RSS of 205.5 MiB, including untimed correctness checks and
transcript validation. The offline [analysis](../scripts/engine_study.py)
takes about seven seconds here. The [archive](../results/engine/)
contains every query duration and comparison verdict, plus summaries
and paired decisions. To reproduce these summaries offline use

~~~bash
python scripts/engine_study.py --out results/engine --verify
~~~

