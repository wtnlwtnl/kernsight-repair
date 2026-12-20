# Which part of a pytest lookup can be cached?

## Why a new repair?

The previous [path study](path-cache.md) made an explicit
static-tree assumption. Its forward repair D passed the suite
and restored timing on the three collections. It missed a new
conftest file in a deliberate violation of that assumption. The
installation at [pytest 614f539](https://github.com/pytest-dev/pytest/commit/614f5394b50ac88b7aa4e97b43acb08aca383d95)
continues to probe for the file. Keep all of those earlier results.
This follow-up was designed after seeing the failure. The previously
recorded profile spent 1.174 seconds in _getconftestmodules, including
0.291 seconds in _importconftest. We have read both functions but
have not measured the edits below.

We want to support a working tree in which configuration files
can appear and disappear **between** path lookups. No concurrent
writers. Work on a Linux file system with a fixed directory tree,
including the targets of directory symlinks. As in the historical
implementation, modules that were already imported need not be
reloaded after file updates. Preserve lookup order, the cut directory,
the no-conftest switch, classification of paths on each call and
the manager's existing import machinery. No assumption of a particular
number of tests, depth, path string or query order.

## Two independent candidate changes

Start from the deployed code. Keep the original manager lifetime
test and do not introduce global manager references.

* **L** builds the candidate list once per (lexical directory, cut
  directory) pair. Store only path names. Visit the candidates from
  root to leaf every time, with the original file checks and imports.
* **K** remembers resolved keys for ordinary absolute conftest files
  in a stable directory tree. For a relative path or a leaf symlink,
  perform full resolution every time. Leave the existing module cache
  unchanged. A prior negative check must never suppress a new file.
* Share neither cache entries nor references across managers. Bound
  each cache at 256. Try both edits separately and in combination.
  Rank L before K using the profile. The previous winner D remains an
  external comparison. Neither the parent nor D is eligible as a new
  candidate. No edits can be applied to an unrecognized file.

## Guard and measurements

1. Under the same pinned historical environment and sources as the
   previous study, run two fresh processes per version on each
   panel. Keep the stable-pass intersection of the same six installed
   modules, the ordered nested, sibling and empty lookups, manager
   release at both checkpoints, and the previously diagnostic
   late-file test. **Now require that the late file appears.** In
   addition, compare sequences of lookup results to the installation
   after adding and removing different conftest files, alternating
   the cut directory, disabling and enabling lookup, switching a
   leaf symlink and crossing the cache size with different directories.
   Include a separate out-of-domain diagnostic that retargets an
   ancestor symlink. Never count a crashing diagnostic as a pass.
2. Independently repeat the two-phase, 400-test benchmark on the
   nested layout as primary. Repeat on empty and spread. Keep the
   16 original reference requests, 21 previous observations followed
   by 12 installed, two-reading onset, saved test order and status
   checks, a strict saving over 20% and 1.5 times the reference median
   per stage and for the sum. Set the separate pseudo-random schedule
   seed to 94781409 and vary the Python hash seed between matched
   requests. One CPU. No reusing earlier measurements or detections.
3. For each layout collect the complete measurements on the installed
   version and three new choices at each of three pilot and sixteen
   confirmation inputs, in random order. Use the two-site procedure
   with 12 votes for each claim and evaluate the selected action even
   if other measured arms are successful. Apply all behavior gates.
   Keep missed and premature detections as nonreturns. Use the five
   bindings including D on 20 new assessment requests (11 votes for
   each condition). Check the same ceilings for each alternative
   and each deadline set. Report the original job and two-stage
   targets separately, as well as conditional reports. The first
   question is whether a deployment-qualified report for the nested
   job survives assessment at both deadlines. The larger range and
   the other two layouts are descriptive.
4. Report any performance loss from checking the filesystem. Include
   median times for both stages, calls actually made and those
   a nominated decision would need. Do not reinterpret a rejection
   as a successful repair because some conditions were favorable.
   This is a follow-up on the same reported regression. Program
   executions with a fixed script are not independent projects.

## Outcome

[663 launches](../results/refresh) included 36 independent check sessions
and 627 timing sessions. All four deployed and candidate versions
retained the 393 stable passes, released both groups of managers and
agreed on the live file sequence including 261 capacity lookups. The
earlier D failed ten of the 17 live queries. The parent failed nine.
When a directory symlink was redirected, only L and the installation
followed it correctly. K and LK must not be used across such a change.
These are limited observations of compatibility.

All three alarms arrived at zero-based position 22. **No layout
returned a supported decision**. The larger changes in the timing
table are measurements of specific variants and do not override the
selection or confirmation failures.

|Layout|Pilot choice|Decision executions|Installation|L|K|LK|D|
|---|---|---:|---:|---:|---:|---:|---:|
|Nested|None|12|1248|709|1049|497|375|
|Empty|L, unconfirmed|44|994|469|970|499|374|
|Spread|None|12|1707|911|1353|723|561|

Times are the median of the summed collection and test times in ms
over 20 new requests. The 20-run ceilings came from the original
16 parent measurements. For nested they were 51.83 ms for collection
and 479.19 ms for tests, plus the sum constraint and relative threshold.

On nested the 3 pilot pairs gave LK **zero** votes for the job.
The measured pilot median was 666 ms, above the 531 ms total ceiling.
The unused confirmation and assessment measurements for LK then
yielded 13/16 and 12/20 hits with both stage deadlines, respectively.
Neither singleton passed. One cannot retroactively make LK the
nominee without invalidating the test. On empty L lost confirmation,
though it received 13/20 assessment hits. On spread LK received only
3/20 two-deadline hits. D's better medians come with a repeatable
behavior failure under this changed specification.

### Reproduction

Prepare the environment in [the original case](path-cache.md). Source
and decision verification are separate so that the second command also
works from the distributed records alone.

~~~sh
python scripts/refresh_trial.py --out results/refresh --verify-source
python scripts/refresh_study.py --out results/refresh --lookup results/lookup --verify
python -m pytest tests/test_refresh.py
~~~

To run a new timing campaign on a permitted CPU, use a new output
directory. The exact timings and transient pilot effects may change.

~~~sh
taskset -c 0 python scripts/refresh_trial.py --out runs/refresh
python scripts/refresh_study.py --out runs/refresh
~~~
