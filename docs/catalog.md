# A fresh deployment test on eight SQLite indexes

The previous scope and target results informed this protocol. This is the
first test of the target-range procedure using its own **live sparse**
measurement schedule. We have seen the downloaded file, schema, index
definitions, row counts and library version, but have not measured queries
or computed query plans. No outcomes will enter tuning on this workload.
This is a deployment experiment we constructed, not a claim about an
actual production incident or the authors' intent.

## Database and release choices

Use Luis Rocha's [Chinook 1.4.5 SQLite example](https://github.com/lerocha/chinook-database/tree/7f67772503d71ba90f19283c38e93923addb43fa).
The project describes real music metadata, fictitious contacts and generated
sales. Download the pinned SQLite file, verify its digest and work only on
private in-memory copies. Do not execute the SQL distribution or change
the file. Use Python sqlite3, no server and no external service. Store
aggregate output comparisons and timing information only.

Of the eleven named secondary indexes in the original schema omit the
two on tables with fewer than 100 rows and the PlaylistTrack index that
duplicates the leading column of its composite primary key. Vary the
other eight. Installation flips every bit. Use every one of 256 possible
initial assignments, plus a no-change sham for every eighth assignment,
in each of the following two workloads. Randomly interleave all 576
episodes using seed 6135280. A missing index is neither a bug label nor
guaranteed to be beneficial to restore.

Each request runs eight serial parametrized reports, in the order below.
Select one parameter per query uniformly with replacement from distinct
non-null keys in the corresponding column. Compute integer counts and
integer aggregates only. Fix literal SQL, bindings, schema handling and
sampling code before measurements. Use one query invocation per slot.
A second mode adds joins to couple the access paths.

|Index on|Direct report|Additional relation for joined report|
|---|---|---|
|Album.ArtistId|Albums|Tracks in those albums|
|Invoice.CustomerId|Invoices|Their invoice lines|
|InvoiceLine.InvoiceId|Purchased tracks|Track metadata|
|InvoiceLine.TrackId|Sales of a track|Related invoices|
|PlaylistTrack.TrackId|Playlist memberships|Related playlists|
|Track.AlbumId|Album tracks|Album metadata|
|Track.GenreId|Tracks of that genre|Playlist memberships of those tracks|
|Track.MediaTypeId|Tracks in that format|Sales of those tracks|

Build all 256 private bindings, one SQLite connection per schema.
Keep the original extra indexes. Use read-only queries after assembly,
no statistics retraining and the library's default planner. Check
integer answers with an independent dictionary-based implementation on
every new input, outside the timer. During preflight check all bindings
on fixed ordinary and exceptional inputs, and the expected shape of
EXPLAIN QUERY PLAN. This is read-only application traffic. Index
migration time, storage, write costs, cold starts and concurrent clients
are outside the measured contract. The result estimates warm **query**
latency. No recommendation to create an index in production is implied.

## Online procedure

Warm three requests. Collect a further 20–28 previous requests with the
switch chosen uniformly, then 12 installed requests. Use the fixed
combined alarm and the two-request projected ranking. The first 16
measured requests set the reference. An early alarm consumes the trial.
Use the **overall job** target as primary, more than 20% saved and total
duration within 1.5 times the sum of reference medians. Also report the
[target ranges](ranges.md), allowing individual limits and variations of
±5 percentage points as the primary range. Measure each query from the
execute call through retrieving the aggregate result. Use the sum for
job time. Exclude dispatch, input generation, output checking, logging,
plan inspection and experiment infrastructure.

For the primary live ranking, attribute each affected query to the named
optional indexes actually used by its previous plan and no longer used
after the change. Sum the projected excess scores for queries mapped to
each such index. Where no positive score is mapped, give zero. Break ties
by projected score at the query position associated with that index,
then by schema order. Consult the plans for the same two requests used
by the alarm. Do not consult any intervention or assessment observation
for ranking. Record these plan diagnostics separately. An index planned
in a query may not have caused any speedup.

Freeze the three highest-ranked slots. On every eligible episode, run
the three-request pilot on all six singles or pairs and control. Confirm
only the first eligible action on the 26- or 13-request schedule, using
the range trial's exact pruning. Resolve the next arm list before its
input is measured. No more than 73 timed decisions. Randomize the order
of the versions. If a level-zero claim survives, switch the private
binding and compare four additional inputs (NULL, negative one, zero
and above the greatest key for every parameter) against the installed
binding and the independent oracle. Do not time these as decision
requests. Retain in the replica only if all match. Record the observed
final state and reset the binding before shadow measurement. On errors
or vetoes restore the original. Include the execution record and any
abstentions. A matched request has a shared input but distinct executions.

## Comparison and independent assessment

Independently on every eligible episode, collect 29 new matched blocks
with all 36 actions of size at most two plus control. Randomize arm order.
Compare the same policy as above, direct projected query ranking without
the plan information, static plan ranking by number of lost index uses,
and schema order. The main paired contrast is between plan plus timing
and timing alone on the shadow blocks. Also compare the top two with
split and corrected simultaneous confirmation and all six shortlisted
actions with corrected simultaneous confirmation. Retain the same
overall target, the same independent output checks and an 80 measured
call cap per policy. For split comparisons use the first three as pilot
and the first n subsequent draws, for simultaneous use the first n.
Report the first-ranked singleton alone with a fresh check as well.
A sparse and a dense execution on separate streams can disagree even
when they implement the same decision. Never pool them as independent
programs. Include in all primary denominators the no-alarm releases.

For **every** release independently draw 100 additional matched blocks.
Execute the 37 variants plus full restoration of all eight indexes.
Compare the first 20 with earlier experiments, and take the full
100 as the primary assessment here. Require agreement of all retained
answers, a strict majority meeting the target, and no qualifying strict
subset for empirical minimality. Also check the positive majority
miss condition against every proper subset, report its ties separately,
and check the largest range returned using the same 51-vote criterion.
Use this exhaustive one- and two-index assessment to count recoverable
opportunities, shortlists missing all such opportunities and overbroad
actions. A whole release passing when a singleton or pair passes is
definitely excessive. A lack of a passing singleton or pair cannot
justify calling all eight necessary.

Use disjoint hash-derived tickets per episode and phase and record the
order of actual invocations. Treat the two workloads and the repeated
use of the same eight indexes explicitly. They are not independent
databases. Keep the actual version, isolated CPU and wall and peak
process memory in the archive. Other studies on this host can contend
for shared resources. Reconstruct every decision offline from observations.
Keep commercially sensitive data and live services out of the experiment.

### Implementation choices and preflight

[SQL, oracle and ranking](../kernsight/catalog.py) and
[trial recorder](../scripts/catalog_trial.py). The eight key domains
have 204, 59, 412, 1,984, 3,503, 347, 25 and 5 distinct values in query
order. A development preflight with seed 20261222057 and the four edge
values matched the independent implementation on every workload and
binding. Every plan referenced only present named indexes. These checks
preceded scored calls. Use CPython 3.12.14 linked against SQLite 3.53.1
in this study. The data file is 1,007,616 bytes. The indexed preflight
used about 542 MiB peak RSS for 256 simultaneous connections on Linux.
No contact details, customer names, employee records or SQL dumps are
included in the evidence.

Use the same four deterministic edge queries from the preflight as an
extra application condition for every shadow policy and for assessment.
The live controller also runs them separately after timing. The first
ranked singleton gets up to 29 fresh blocks without a pilot. The
simultaneous arms use their respective corrected thresholds unchanged
along the ordered path. Static plan scores break ties by schema order.
Count a named index each time it disappears from an alarm query's plan.
Prepare all database states in RAM. Stop and report an invalid installed
answer, unrecognized source, mismatched transcript or unexpected query
failure. For interrupted trials retain the journal, resume between
complete episodes, and document re-executed work.

### Replay

The [offline verifier](../scripts/catalog_study.py) never opens an example
database. It checks disjoint tickets, recorded plans and orders, alternate
actions, every actual prefix and the final binding. Ranker comparisons use
the same shadow timings. For each assessment candidate the independent
oracle supplies the output verdict. In addition to the post-trial veto,
all four special requests must pass to classify an action as feasible.
The positive timing range uses ordinary matched requests. Count observed
edge failures separately.

~~~bash
# Archived measurements
python scripts/catalog_study.py --out results/catalog --verify

# New measurements. Full source validation needs the SQLite library above.
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 taskset -c 0 python scripts/catalog_trial.py --fetch
python scripts/catalog_study.py --decisions runs/catalog-decisions.csv
python scripts/catalog_trial.py --verify-source
~~~

Choose an available CPU for the optional timing step. SQLite builds must
support in-memory deserialization. For an offline readout, versions of
the database library need not match the measurement host.
