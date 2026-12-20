# A forward patch in an upstream test suite

## Case selection

[PROJ issue 3629](https://github.com/OSGeo/PROJ/issues/3629) is a report
from the author of a [SQLite reproducer](https://sqlite.org/forum/forumpost/bcc4375032).
The author reports that an upgrade from SQLite 3.40 to 3.41 took
**proj_test_cpp_api** from about 18 to 39 seconds. The subsequent
[application fix](https://github.com/OSGeo/PROJ/commit/d76b48e700d56fab2ff0480d952c174a4108c8c4)
changes only SQL definitions. The SQLite maintainer also reports a
[planner fix](https://sqlite.org/src/info/aa6bd6dff751223e) in 3.42.
This lets us study a forward patch to application code without
downgrading the dependency, test partial patches in the exact
upstream program, and use a later release as a comparison.

This is a purposive case. We looked for recent public reports of
SQLite planner regressions, then inspected reproducibility, source
changes and the size of available patches. The reports included a
[LEFT JOIN](https://sqlite.org/forum/forumpost/47e9a43fba),
[a window update](https://sqlite.org/forum/forumpost/8ab195fd44)
and [repeated CTEs](https://sqlite.org/forum/info/93fe62ebf606268d597ade75e90947312331e346e19aaadbe9f828057978d8c9).
We chose PROJ because it comes with an actual application fix
spanning multiple sites and a named, measurable upstream workload.
The expected direction and reported fix are known. We have inspected
the published plans, the changes and the source, including the names
of upstream test groups. Builds have started. No local plans or test
timings for these variants have been examined. This document records
the primary analysis before executing the application. No external
registration or independent random sample of projects is implied.

## Program and actions

Use the checked official source snapshot of the fixing commit and the
[exact parent schema](https://github.com/OSGeo/PROJ/blob/b302ae7dc1f8be5d7530e00fa6c40706756e5a6b/data/sql/proj_db_table_defs.sql).
Compile one release build of the upstream C++ test executable. Use
the same settings for all trials with optional network and TIFF
support off and the project's version of GoogleTest. Load a local
shared library built from the official amalgamation for each SQLite
release. No changes to the installed system. Use the same PROJ data
and auxiliary test files throughout. Build on one CPU. Keep a record
of any necessary build or preflight compatibility changes.

The treatment is a bit set with four positions, one per changed view
in file order. The empty action is the parent. The full set is the
maintainer's exact change.

|Bit|View|Dependency among these views|
|---|---|---|
|1|coordinate_operation_view|None|
|2|coordinate_operation_with_conversion_view|1|
|4|crs_view|None|
|8|object_view|1 and 4|

Apply a whole changed view or leave its previous definition intact.
Build all 16 variants on identical tables. Check the SQL endpoints and
record data and library hashes, linkage, views and row checks. Never
alter production databases. Fresh process launches use read-only
source data or disposable copies.

## Outcome

Run the **whole** upstream GoogleTest binary in its normal order and
with its data paths. Preserve all selected cases. Use the suite totals
reported by GoogleTest, in integer milliseconds, summed into five
groups of tests. Use the suite names for CRS (crs), operations
(operation), factories (factory and FactoryWithTmpDatabase), I/O
(io and suites with names beginning with json or wkt), and all other
suites including the C API. Use case-insensitive matching. Every
test belongs to exactly one group. Require positive times. Use their
sum as the job cost. Also report total process wall time as a check.
An invocation is valid if it completes successfully with the same
ordered test names and statuses as the reference. Check unanticipated
failures and missing data before timing. Report exceptions and preserve
failed actions. A failing control or corrupt execution stops collection.

Behavioral guards on each binding compare full sorted row values with
types, duplicates and column names for the four views with the parent.
Changes in declared affinity are intentional. Passing the tests and
the row checks does not guarantee identical behavior for all external
queries, comparisons, clients, data or planner versions.

## Trial

1. Warm the binary outside the measurement on the reference and
   deployment. Run 23 launches on SQLite 3.40.0, then 12 on 3.41.0
   with the unchanged parent schema. Use the first 16 invocations
   as the reference and the existing combined, consecutive contract
   alarm on the rest. Require the first alarm at or after the change.
   Report a marked-onset check separately if the alarm fails.
2. Compare EXPLAIN QUERY PLAN for a keyed lookup of all columns with
   authority EPSG and code 4326 on each parent view in the two
   releases. These probes diagnose plan changes and do not time
   candidate edits. For each view count distinct sources losing a
   SEARCH. Remove losses already seen when probing its changed
   dependencies, in order to attribute a repeated plan symptom to
   the first affected site. Rank by this count, breaking ties by
   file order. Take the first three. This heuristic can exclude a
   necessary edit. The site list itself requires the known patch.
3. Use the existing pilot on exactly three new matched blocks.
   Include the current program and every singleton and pair in the
   shortlist. Use the ordinary target, a strict saving over 20%
   and deadlines of 1.5 times the warm median at every group and
   on the sum. Freeze the proposed action and all simplifications
   before confirmation. If nominated, run exactly the panel required
   by that action, 26 blocks for one edit or 13 for two. Use 18
   or 10 votes respectively, as in the three-site design. The method
   may abstain. Never substitute another nominee after seeing a
   result. Record inference even on a mistimed alarm, separately
   from the end-to-end result.
4. On **20 further blocks** run all 16 variants in random order,
   including the full upstream patch, even if the method abstains.
   Check support at 11 votes per condition on these new launches.
   Show all 16 medians, validity and hit counts with and without
   group deadlines. Check all 32 masks and the reported radius,
   fixed and one-switch policies. Assess the diagnostic shortlist
   against the complete table of alternatives. Report any qualifying
   options outside the shortlist, including larger actions. These
   comparisons are descriptive and may be affected by running many
   alternatives together.
5. Compare parent and full repair on 3.40.0, 3.41.0, 3.41.2 and
   3.42.0 in five additional randomly ordered blocks. This checks
   whether the change and its fix are specific to the affected
   releases. These few runs do not support a separate error claim.

Use a single assigned CPU throughout and deterministic random
permutations from seed 36294100, independently keyed by phase and
block. Keep a per-launch journal, including test digests, order and
timings. Resume interrupted work only with matching binaries,
metadata, environment and schedule. Preserve all completed
measurements, including negative decisions. Preflight executions
and assessment blocks do not count toward the decision budget.
Report their costs separately. The inputs here are the same
upstream tests on every launch. New launches are not new user inputs.
OS variation and temporal correlation limit distributional claims.
This is **one** historical application episode, regardless of how
many launches it requires.


## Preflight amendment before the first measured block

The first unmodified **reference warmup** failed. The initial build
disabled optional TIFF support, and upstream tests unconditionally
use TIFF grids. Six GridTest cases could not create a grid and
one C API test for a TIFF filename threw on a null pointer.
[The seven names](../results/proj/preflight.json) remain in the
record. A total of 1,227 of 1,234 tests passed. No measured launch
was recorded and no affected-release test invocation had run.
At this point we had the source, plans, diagnostic ordering and
all engine row checks. All 64 combinations of release and schema
matched all four reference view outputs.

Reconfigure the same sources with **TIFF enabled** for every
invocation and check its library digest along with libproj and
libsqlite3. No test filter, no source patch and no change to
thresholds. Keep the entire existing schema and plan panel, verified
by digest. Repeat warmup and require every upstream test to pass.
On the measurement host, Debian 13 on x86-64, the installed runtime
was libtiff6 4.7.0-3+deb13u3. We unpacked the
[matching development headers](https://deb.debian.org/debian/pool/main/t/tiff/libtiff-dev_4.7.0-3+deb13u3_amd64.deb)
locally. The package SHA-256 is
06b5847f751423fa8dfe1a05dca9bdf1e6deb51fee254c5d2407ed4e32bb0a17.

### Rebuild and remeasure

The archived replay only needs the research dependencies. To run
new measurements, first review the pinned historical software.
Use an isolated Linux environment with Python 3.12, a GCC toolchain,
CMake 3.31.6, Ninja, a dynamic libtiff with headers and a system
Python (here 3.13.5) dynamically linked to libsqlite3. Use the
optional --tiff-include and --tiff-library arguments for nonstandard
locations. All variants are built under the local root. Select
one available CPU number for collection. The build needs no
system-wide installation.

~~~bash
python scripts/proj_build.py
python scripts/proj_runtime.py
taskset -c 0 python scripts/proj_trial.py
python scripts/proj_study.py
~~~

Use --offline on the build with already downloaded, checksum-matching
archives. The runtime builds each binding from a separate copy
of the same upstream database. It replaces only the four named view
definitions, checks the SQL, then compares the unordered multisets
of full records as hashes, retaining storage types and column order.
SQLite text is in UTF-8 and reals use binary64 encoding. Review
hashes and the linked libraries before resuming interrupted
measurements with --resume on the trial command.

## Results

The [replay](../results/proj/study.json) includes all 470 launches,
each with the same 1,234 completed, passing cases. In the monitor the
median sum of suite times rose from 21.366 to 53.062 seconds. Combined
and total-only alarms both fired at index 24, the second launch after
the switch. Plan losses ranked the four bits 8, 1, 4, 2 (9, 4, 4, 1
distinct residual losses). The pilot nominated bits **1+4**. Its most
frequent symptom was at bit 8, which is absent from that patch.

The 21 pilot and 52 confirmation launches together took 2,978 seconds.
The following rows all refer to 1+4. Every miss was due to the
operations group exceeding 9.84825 seconds.

|Phase|Median total (s)|Job hits|All limits|Threshold per condition|
|---|---:|---:|---:|---:|
|Confirmation|23.165|13/13|9/13|10|
|Assessment|24.915|20/20|12/20|11|

**Abstain.** The held-out assessment supports the pair at the anchor
and the fixed pair over all 32 deadline sets. It does not support
the particular simplification proposed for eight sets. Thus this
example exhibits both a missed fixed repair and a reason to distrust
an unconfirmed rule. Both singletons had zero hits at the anchor.
For the job alone, bits 1+2 also passed (20/20), but had no hits at
the anchor. Its second site lay outside the shortlist. Bits 1+2+4
and all four sites met all limits 20 and 19 times respectively.
Neither larger patch was minimal. The 320 assessment launches took
12,828 seconds.

In the separate 40-launch release comparison, the full patch to
parent ratios (median of five pairs each) were 0.994, 0.355, 0.377
and 0.970 in release order. The large benefit was localized to
the two 3.41 releases. These timings describe one host, one program,
one test suite and the database shipped with it.

~~~bash
python scripts/proj_study.py --out results/proj --verify
~~~
