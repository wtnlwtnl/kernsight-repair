# A different guarantee for high service levels

## Why a different sample design

A majority is relevant for a typical request. Many services have more
demanding objectives. A statement that more than 90% of requests both
restore output and pass the time limits is materially different from
a statement about 50%. Changing the label on a majority study cannot
answer this question.

Let q in (0,1) be the required fraction. The action S needs valid timing
success with probability strictly greater than q. Every nonempty proper
subset T needs a **valid** miss with probability strictly greater than
1−q. This suffices to exclude each T from meeting the same requirement.
The two directions are now asymmetric. At q = 0.90, a subset missing
roughly a quarter of requests may already be unacceptable, even if it
is typically fast. A mismatch cannot be counted as a valid timing miss.
The sampling assumptions and independent veto in [the original
method](ranges.md) are unchanged. The outcome concerns a per-request
joint predicate with matched control. It does not compare two empirical
percentiles of latency.

## Non-vacuous designs

Before any confirmation outcomes, fix n_R fresh nominee executions
and n_F executions for each of m proper subsets, using the same control
on common requests. One early prefix of n_F requests is sufficient
for all subset columns. Use k_R and k_F from the respective exact
binomial tails under q and 1−q, at level 0.05 for each. The first
false level still has a fixed failing coordinate, even though the
horizons differ. The supported level is the minimum of the two kinds
of order statistics. For exact pruning substitute the individual
horizons and cutoffs in the lower and upper bounds. An unobserved
nominee output may still veto the result. The proof of necessity for
each remaining cell in [the cost analysis](optimality.md) uses that
column's remaining sample count.

Write h(p) for the smallest positive integer with p raised to h(p)
at most 0.05. Even complete success in fewer draws is too frequent
under that null. More generally, if a deterministic increasing rule
can ever assert the anchor, it must do so on all-perfect votes.
Under one least-favorable column with success rate p, every other
column always succeeding, the probability of the all-perfect input
is p raised to its own number of observations. Therefore at least
h(p) are necessary on that path. This also applies to a deterministic
adaptive rule whose query schedule on the perfect path is fixed. Use
a row law with the unique random coordinate taking extreme ordinal
values and no veto. It need not hold if a favorable decision is
itself randomized.

With the mandatory matched control, the tight minimum number of
confirmation executions needed for **any** positive claim is

    h(q) + m h(1−q) + max(h(q), h(1−q)).

For a singleton use 2 h(q). One can attain the bound by the all-success
rule with common controls. This is a feasibility result. It gives no
assurance of adequate power. At q = 0.9 the shortest possible test
of a pair needs 29 executions of S, two of each singleton, and 29
controls. Adding the usual three full pilot blocks costs 83, exceeding
the 80-call budget. At q = 0.95 the same pair requires 59 nominee
observations but a single valid miss by each subset can suffice.
The correct cutoff is calculated with integer arithmetic, including
the equality at 0.05.

For the high-service-level comparison shorten the pilot to two blocks
of the six single or paired changes plus control. Pick the first
action passing both requests with each proper subset validly missing
at least once. This pilot is shared by q = 0.90 and q = 0.95. It makes
no statistical claim. Keep the strongest no-retry and veto rules.

|q|Total budget|Nominee k/n|Each subset k/n|Maximum cost, single / pair|
|---:|---:|---:|---:|---:|
|0.90|80|29/29|2/3|72 / 78|
|0.95|160|59/59|3/14|132 / 160|

Use all three subset draws at 90% since four would raise the cutoff
to three. At 95% use the remaining capacity for both subsets.
The short nominee schedule has low power. For instance even with
success probability 0.95 it gets 29 consecutive wins only 22.6% of
the time. Equal-length confirmation for all four arms cannot yield a
90% pair claim under 80 calls. No 95% claim can fit in 80 calls even
with the action supplied for free.

## New software and selection

The [first SQLite study](catalog.md), [replication](replication.md)
and [window audit](window-audit.md) were designed before this test.
Here we have seen only their progress counters and episode durations.
We looked for DuckDB issue reports on the 1.5.6 to 2.0 transition using
public GitHub title and body searches for regression, disabled optimizers
and slow queries. We sampled eight cases with locally constructible data,
SQL and a plausible small forward change. We read the reports including
performance assertions, symptoms, prior experiments and some suggestions.
We have verified the availability and identity of the three published
Python wheels but have not measured any queries on them. These are
adaptations and manually designed edits selected from known problems.
An upstream report is a motivation, not a timing measurement or label
on this machine.

Use 1.5.6 (069cc9f9b5), 2.0.0 (d54cbbe3df) and 2.0.1 (8d78114e90).
The third is a subsequent patch release. It is not assumed to fix any
particular report. Pin the [wheel digests](../manifests/duck.json).
Use disposable one-thread, in-memory databases, no extensions, remote
data or external writes, with each engine in a separate process. Time
execution and fetching of the complete small result, excluding Python
input construction, IPC, validation, and database creation. Keep SQL
parsing and planning inside the measurement. The study does not test
mutation of persistent schemas or data, or switching between on-disk
database formats.

|Issue|Operation and adaptation|Candidate forward change|
|---|---|---|
|[27436](https://github.com/duckdb/duckdb/issues/27436)|Walk a sorted graph for five levels. Reduce to 400,000 edges and use arithmetic endpoints.|Unroll the five levels with duplicate elimination per level.|
|[27574](https://github.com/duckdb/duckdb/issues/27574)|Integer addition, shortened batch of scalar statements.|Use one ordered VALUES relation.|
|[27072](https://github.com/duckdb/duckdb/issues/27072)|Two correlated projections of one struct key in a recursive query. The report concerns work counts.|Move the known key predicate before the inner correlation.|
|[28124](https://github.com/duckdb/duckdb/issues/28124)|An outer struct with a largely unused payload. An opportunity known in 1.5.6, not a claimed new regression.|Project the scalar key while preserving multiplicity.|
|[28131](https://github.com/duckdb/duckdb/issues/28131)|Blocked matches on fixed-size arrays. Use 64 dimensions, deterministic numeric vectors and fewer rows.|Form a materialized intermediate of scalar similarities.|
|[28093](https://github.com/duckdb/duckdb/issues/28093)|Small document and posting tables with a nested independent scalar.|Compute scores once before joining unique names. Preserve the scalar cardinality check.|
|[28179](https://github.com/duckdb/duckdb/issues/28179)|List sort with repeated matches, a development-build report. Use smaller tables.|Materialize sorted values before the join.|
|[29113](https://github.com/duckdb/duckdb/issues/29113)|Four nested constant string splits on an excerpt of generated hexadecimal strings.|Eliminate constant non-null guards.|

Freeze the query generator, independent answers and boundary tuples
after checking syntax and semantics on all bindings. Record any
adaptations to those inputs before scored work. The generator must be
independent of user data and randomize ordinary inputs. No source or
code from a discussion is executed. Use explicit reviewed templates,
not a general SQL rewriting engine. Any failure on an input is recorded.
No tuning or removal by achieved speed.

## Matched execution

The same upgrade can affect a collection of queries. Use every one of
the 56 unordered triples of the eight templates to build a serial
analytics job. Shuffle slot order, take each triple once with that
upgrade and add a 2.0.0 to 2.0.0 sham on every fourth triple. Use
seed 2348121 to schedule all episodes and independent request draws.
This is **one version pair** tested on a census of constructed jobs.
The release has no injected slowdown or reversal of a historical fix.
Each candidate changes the SQL for its slot only, keeping 2.0.0.

Use the original fixed combined alarm with 16 reference observations
after three untimed warmups, a switch between 20 and 28 requests,
and 12 observations of the new version. Only the first notification
is eligible. Consider no change after a premature or absent alarm.
Use the two-request projected order and the job target first. The
anchor is more than 20% time saved and at most 1.5 times the sum
of the three warm medians. Measure hits on the entire matched job.
Use the usual nested path for optional individual limits and both
harder and easier time limits. The primary endpoint is q = 0.90.

For every timely notification physically switch the statement bindings
in a disposable instance following the two-block pilot and the 90%
sparse schedule above. Check the input results and the four reserved
boundary cases before retaining. End in the original state if confirmation
or a check fails. Log the actual trial separately and reset for the next
stage. Do not try another action. Include the original, alternative
and assessment executions in the archive, together with their recorded
order. Count one execution per version of the entire job, excluding
history and the boundary panel. Randomize execution order within each
matched request. Observe checksums against independent answers.

On eligible jobs collect a separate dense series of 61 requests with
control and all six one- and two-edit options. Use the first two as
the high-level pilot and the next n per coordinate for a common
comparison. Compare 90% and 95% on these identical nominations, also
the maximum balanced allocation on the same budget, and the original
three-pilot median-support method. The latter is a valid method at its
own target. Show what happens when its results are required to meet the
higher service levels on independent observations. Do not choose between
the policies after measurement.

For all jobs, including controls, assess 128 fresh requests with all
eight current-engine variants, a previous-engine binding (the reference
on controls), and the unchanged queries on 2.0.1. Use strict empirical
attainment and strict subset misses at each q separately. Separate ties,
output losses and merely missing a timing goal. For a pair, distinguish
a smaller valid alternative that suffices. Report timing for the three
versions and forward edits by operation too, preserving repeated uses.
The main comparisons are conservatism versus late acceptance under a
higher target, and whether a limited forward fix can recover performance
on the new engine. Report every stage, not only successes. A better
aggregate under one engine does not license a database migration.

## Reproduction

Use the controller environment described in [the reproduction
guide](reproduce.md), CPython 3.12, Linux x86-64 and uv. The database
packages stay outside the controller. Build fresh environments.

```sh
mkdir -p runs/duck-env
for version in 1.5.6 2.0.0 2.0.1
do
    uv venv "runs/duck-env/$version" --python "$VIRTUAL_ENV/bin/python"
    python -c "import json; print('duckdb==$version --hash=sha256:' + json.load(open('manifests/duck.json'))['versions']['$version'])" > "runs/duck-env/$version.txt"
    uv pip install --python "runs/duck-env/$version/bin/python" --only-binary :all: --require-hashes -r "runs/duck-env/$version.txt"
done
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
python scripts/duck_trial.py --preflight
taskset -c 0 python scripts/duck_trial.py
python scripts/duck_trial.py --verify-source
python scripts/duck_study.py
```

Choose one available processor for the timed run. Resume a partial
journal only under the same environment with `--resume`. The offline
source check recomputes reference digests and checks the order,
horizons, decisions, and binding state. The worker returns results to
the controller during measurement. The archive retains digests, verdicts
and timings, so checking it does not independently re-execute the SQL.

Before scored execution, each of the two versions of each query was
run **untimed** with seven inputs in all three engines. All 336
outputs agreed with their Python references. The panel included in
these checks exercises known boundaries, so the four panel inputs
are regression checks rather than blind tests. The ordinary request
tokens are distinct across stages and jobs. A finite input domain
allows identical parameter values to recur. The common dense arm
pool caps balanced comparisons at the available 59 post-pilot draws.
This cap binds for the 95% singleton.

## Results for the real 1.5.6 to 2.0.0 transition

Every result agreed with its independent oracle. The first alarm
was timely in 49 of the 56 jobs, premature in six and absent in one.
One unchanged job among 14 had an alarm after the nominal switch
and two before it. At 90%, an action needs at least 116 hits in the
128-request assessment and each proper subset needs 13 valid misses.
Twenty-three changed jobs had an adequate one- or two-edit action,
including 21 with an eligible alarm. Only two of these alarms
ranked an adequate singleton first. Using all three rewrites met
the goal 37 times, in 23 of which fewer edits also sufficed.
Going back to 1.5.6 met the joint time and saving goals 35 times.
Moving on to 2.0.1 met them zero times. These are job counts.

The first row below is the physical trial. Remaining rows are
counterfactual replays on separate, common comparisons. The three
middle evaluation columns give the number with support at the job-only
anchor when assessment uses the indicated success fraction, irrespective
of what the policy tested. The last requires support up to the entire
reported level at the policy's own fraction.

|Design|Calls|Returns|Pairs|50%|90%|95%|Entire|
|---|---:|---:|---:|---:|---:|---:|---:|
|Live 90%|1,263|5|4|5|4|2|4|
|Unequal 90%|1,209|3|2|3|2|2|2|
|Balanced 90%|870|1|0|1|0|0|0|
|Unequal 95%|1,631|2|2|1|2|1|1|
|Balanced 95%|894|0|0|0|0|0|0|
|Majority|2,639|14|6|12|5|2|11|

One of the five live repairs, sort + scores in a job also including
keys, had 115 hits. One more would have passed. The other four had
121, 127, 126 and 117. In the last example, rewriting batch and walk
on 2.0.0 met the goal where the old engine alone did not. The live
trial used 40 additional executions for functional checks, separate
from the decision cost. A complete execution of every selected
confirmation schedule would have cost 2,900. The live and common
panels have different requests and contexts. A difference of a few
acceptances gives little evidence of stable superiority. There were
no high-service returns on the 14 unchanged controls. The majority
replay did find a useful rewrite once on a control. A faster query
can be available even in the absence of a release.

Median times in milliseconds over 21 bundles × 128 assessments for
each question follow. Each forward change runs by itself in its job.
Repetition here measures variation with inputs and companions.

|Query|1.5.6|2.0.0|2.0.1|2.0.0 with edit|
|---|---:|---:|---:|---:|
|walk|5.571|17.343|16.502|9.662|
|batch|11.045|15.295|14.394|2.366|
|lateral|3.935|5.698|5.292|5.073|
|keys|4.681|5.239|5.358|3.267|
|bands|12.937|21.388|21.871|9.622|
|scores|3.953|11.864|3.885|3.928|
|sort|4.276|26.373|27.600|4.235|
|parts|16.399|31.403|29.950|24.151|

Two interruptions split the shuffled schedule after 26 and 47 jobs.
The journal preserved completed cases and repeated the incomplete
one each time under the same program and worker checks. The recorded
1,444 seconds of wall time for measurement cover the final segment,
including replay checks on earlier cases. The preceding logs record
1,625 and 1,384 seconds through those two checkpoints. The three
segments therefore account for at least 74 minutes. The archived
log and source verification recomputed the reference digests for
all 70 episodes.

[Timings and summaries](../results/duck/) ·
[Independent policy replay](../scripts/duck_study.py)

~~~bash
python scripts/duck_study.py --out results/duck --verify
python scripts/duck_trial.py --out results/duck --verify-source
~~~
