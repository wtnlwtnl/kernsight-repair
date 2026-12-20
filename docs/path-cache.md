# Can a faster rollback bring the original problem back?

## A second audit of pytest 9478

Of two actions retained on [reported regressions](reports.md), a
[broad follow-up on 4824](fixtures.md) found missing behavior.
Here we test the other action. We have seen the performance, original
functional check and motivation for the change. We have also read
the maintainers' proposed fixes. None of the new tests or measurements
described below has been run. We expect the rollback to lose an
important property and want to know whether a smaller forward change
will work. This is a design and backport study with known repair hints,
without blind patch generation.

At [614f539](https://github.com/pytest-dev/pytest/commit/614f5394b50ac88b7aa4e97b43acb08aca383d95)
a maintainer removed a global method cache because a cache entry can
hold the whole plugin manager alive after the caller drops it.
The one-line action in the earlier trial restores this cache. It
preserves the changed assertion rewriting code. Repeat the checks on
the precise installation, parent, focus and complementary transplants.
Materialize four further changes on the installed tree.

1. **D** consults the manager's existing directory map before walking
   up the file hierarchy. An empty list is a hit, following
   [9484](https://github.com/pytest-dev/pytest/pull/9484).
2. **F** saves the result of file versus directory classification in a
   256-entry cache owned by the manager, following the idea in
   [9532](https://github.com/pytest-dev/pytest/pull/9532).
3. **DF** composes these two edits. Use the historical symlink behavior.
   PR [9493](https://github.com/pytest-dev/pytest/pull/9493) later
   changed it separately. These edits are adaptations.
4. **Owned** memoizes the bound lookup in each manager at construction,
   retaining the original 128-entry bound. This direct alternative
   creates a reference cycle which garbage collection may resolve.

Assume fixed root path, import mode and an immutable source tree within
a session. Report a deliberate violation where an ancestor conftest
file appears after the first lookup. It bounds applicability and is
not a gate under the stated workload.

## Tests

Use the [same pinned interpreter](../manifests/report-env/modern.txt).
Set the same version module for all arms including subprocesses. Use
two independent sessions per arm on the same six installed test modules
under testing, named test_config, test_conftest, test_pluginmanager,
test_collection, test_pathlib and test_findpaths. These cover lookup,
import and discovery. Use the intersection of unqualified installed
passes. Record collection and exit errors. Require each witness to pass
in both sessions on the proposed arm. Keep differences and excluded
tests visible. Preflight can resolve missing dependencies and runner
compatibility but cannot change the module list after seeing an
action's result.

In two fresh processes per arm make 8 and then 152 additional managers.
Call the path lookup on the same file once per manager. Drop caller
references, request cyclic garbage collection and count the weak
references still alive after 8 and after 160. The installed case
must release them all for the comparison to be meaningful. Require
complete release at each checkpoint on both runs. Check explicitly
that the path lookup returns the expected result. A live object is
evidence of retention at that checkpoint, not proof of unbounded
growth. This checks the manager issue only. Also repeat an ordinary
nested lookup with two contributing conftests and a sibling directory.

## Timed comparison

Use fresh local processes with the same code and 400 tests in three
layouts. Start with the [original path workload](reports.md), one file
with an ancestor conftest. Include a variant without the conftest and
an 80-file collection in 20 sibling directories below the same ancestor,
five parametrizations per file. Fix the file set before starting each
process. Use the same nested path depth in all layouts. Run the tests
and check test identities, collection order and passes. No external
plugins. Measure the collection and test-loop hooks separately, using
their sum for this two-stage study. Record wall time around pytest.main
for comparison. Start a new process and working directory per request
and binding. Python hash seeds vary between requests.

Compare D, F and DF under the [conditional rule](deadlines.md) first,
using D before F based on the lookup order of importance suggested by
the original profile and upstream patches. We know the edited location.
There is no independent source localization in this follow-up.
Use 21 parent invocations followed by 12 installed observations, with
the first 16 as reference. Score the first alarm with the joint chart.
Give an early or missing alarm zero decisions. Record the same contrast
with an explicit change marker for diagnosis. Time all four variants in
random order per request for three pilot requests, 16 confirmation
requests and 20 new assessments. With two candidate edits use 12 of
16 at confirmation and 11 of 20 for support. Require all checks for
every reported action. Do not substitute another action on failure.

On the 20 assessments also run the parent, rollback, complementary
transplant and Owned in the same random order. Report assessment hits,
test losses and object retention on each arm. Use the same relative
and absolute thresholds as the main experiment. No null hypothesis
test across layouts. The assessment panel is larger than the decision
panel and can change timing.


## Results

We ran the [eight builds](../scripts/lookup_runtime.py) in CPython
3.10.22, using the same version string even in child processes. The
[archive](../results/lookup) has 839 launches. There are 16 suite
runs and 16 probe runs. Per layout there are 33 monitor launches,
12 pilot, 64 confirmation and 160 assessment launches. Timed launches
preserved all 400 identities, their order and all three passing phases.
Full collection took 1,293 s on one logical CPU, with a peak individual
process size of 110 MiB. The machine was shared with other trials.

All eight builds preserved the **393** installed passes on both
runs. Three tests were skipped, two expected failures and two failed
on the installed version. One failure accesses a private HookCaller
attribute unavailable in pluggy 1.5.0. The other, test_conftestcutdir,
encountered an empty list where it expected a module. It passed on the
parent, the single-line rollback, D, DF and Owned. No method gained a
witness by counting such an improvement. The same builds failed the
late-file probe, including D. Only the installed code, F and the
complementary transplant noticed the new file. All ordinary empty and
nested lookups had the expected results.

The parent and the rollback each kept 8 of 8, then 128 of 160 plugin
managers alive in both probes. The bounded cache retains an instance
as part of its key. For the other six builds, the counts were **zero**
at both checkpoints. This challenges the earlier rollback even though
the observed suite and a simple test of the lookup result would have
allowed it. Recovery after two explicit collections does not imply
prompt release in an ordinary process.

### Did the forward change work?

The deployment begins at zero-based index 21. In the nested case the
last parent observation was already high at 1.35 times the job
reference. Pairing it with the first installed observation triggered
an alarm at 21. On empty and spread the alarm fired at 22. Job-only
detection agreed. Ranking was fixed using prior evidence. All three
pilots nominated D alone. Confirmation required 44 decision calls in
each layout, counting the pilot but omitting two unused arms from each
confirmation row in the recorded table.

|Layout|Installed ms|D ms|D confirm /16|D assess /20|D tight /16|D tight /20|Full pytest.main, installed → D ms|
|---|---:|---:|---:|---:|---:|---:|---:|
|Nested|1,196|369|14|15|13|14|1,273 → 448|
|Empty|936|361|14|19|13|18|1,020 → 432|
|Spread|1,305|492|16|20|16|20|1,388 → 567|

Times are medians of sums on the 20 new invocations. The usual vote
requires both stage limits of 1.5 and a saving over 20%. Tight votes
demand a multiplier of 1.3 and savings over 40%. D survived at the
20-point cap of the predeclared range in every layout. These are
**constant** decisions, with no gain over the fixed-choice policy.
The settings reuse one issue and repeated invocations of the same
collection. They provide no estimate across distinct test suites.

|Alternative|Nested hits /20|Empty hits /20|Spread hits /20|Lifetime check|
|---|---:|---:|---:|---|
|F|0|0|0|Pass|
|DF|16|20|19|Pass|
|Parent|17|20|19|Fail|
|Single-line rollback|18|20|20|Fail|
|Complement|0|0|0|Pass|
|Owned|16|19|20|Pass|

These all-stage assessment counts compare paired requests, including
actions which were never considered by the pilot. DF and Owned can
perform well. The goal was to identify a sufficient change. A faster
one need not be necessary. If conftest files can appear during the
session and must be picked up by a repeated lookup, the D decision
must also be withdrawn. A suitable invalidation policy would need
its own tests and measurements.

### Reproduction

Run the first command to reconstruct the decisions offline. The others
require the [checked historical archives and modern child
environment](reports.md#compatibility-log-and-execution). Use the
main Python 3.12 environment and an isolated machine. The final
command verifies the regenerated source and test digests against
the archived experiment. --resume can continue a collection with
unchanged inputs.

~~~bash
python scripts/lookup_study.py --out results/lookup --verify
python scripts/lookup_runtime.py
python scripts/lookup_runtime.py --panel
taskset -c 0 python scripts/lookup_trial.py
python scripts/lookup_study.py
python scripts/lookup_trial.py --out results/lookup --verify-source
~~~
