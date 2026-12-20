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
