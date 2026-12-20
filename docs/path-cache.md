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

