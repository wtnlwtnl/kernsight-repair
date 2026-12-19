# A rollback that appeared to work in pytest

## Selection and scope

The first case in [the report series](reports.md) is
[pytest #4824](https://github.com/pytest-dev/pytest/issues/4824). A profile
pointed to UnitTestCase.collect. Transplanting that function alone reversed
six lines. The measured collection on 1,000 unittest classes, including
the ordering check in our first protocol, qualified. The whole
parent was also fast, but failed that check. The check used a plain class.
Reading the code afterwards revealed that the local transplant skips the
registration of setup and teardown fixtures. The old setup machinery is
also absent. Could existing tests have caught a behavior change? Could a
small forward repair preserve both behaviors?

This exploratory follow-up is fixed after reviewing those observations,
the source of the regression, names and some contents of affected tests,
the maintainer's [first](https://github.com/pytest-dev/pytest/pull/7929)
and [second](https://github.com/pytest-dev/pytest/pull/7931) changes,
their benchmark and measurements, the diffs and later source archives.
We have not run the new panels or measured these candidate changes.
Keep the original series, its one-check decision and all exclusions.
Do not count this follow-up as an extra regression.

## The regression-era check

Use the exact two 2019 snapshots and Python 3.9.25 environment of the
original report. Reconstruct the measured focus and complementary edits,
matching saved hashes. Also try a local alternative C that gives a name
to each generated unittest fixture. Use the setup kind, module and class
qualified name. Target the single fixture decorator in _make_xunit_fixture.
Apply the same rule to the later release below. This is a manual
generalization of the naming idea in PR 7929, which changed **python.py**.
No claim to have invented unique naming or inferred the template automatically.

Compare installed, focus, complement, previous and C on all discovered
tests in the installed snapshot's two changed Python test modules
(testing/python/collect.py and testing/python/fixture.py) and its
testing/test_unittest.py. Use separate test sessions for each module,
with the project's test helper plugin and example files. In addition
run focused probes in fresh processes for fixture scope order on a plain
class, setup and teardown of a unittest class, per-method setup and
teardown, a skipped class, inheritance, and two classes with similar
names. Explicitly check call order including teardown, not just test
collection. One further probe compares the names that a plugin observes.
Report any change to private fixture names separately. Such plugins
could depend on them.

Require the original 1.5 times warm ceiling, the 20% paired margin
and equal collected test counts on the reported case. Use 13 random
paired blocks testing C against the installed release. Compare actual
ordered collected node names too. Follow this with 20 unused paired
blocks, cycling evenly over 250, 500, 1,000 and 1,500 classes, matching
the same operation on the preceding release as a descriptive reference.
Report timing and compatibility independently. No switch in a user service.

## The later repairs as a three-switch experiment

Use the 2020 snapshots in [the frozen list](../manifests/fixtures.json).
Archive hashes identify the installed source immediately before PR 7929,
the PR head, and the PR 7931 head containing the changes of both PRs.
The first PR changed only the production file _pytest/python.py.
The next changed _pytest/fixtures.py and _pytest/nodes.py. Verify the
entire inventory. Construct the unobserved fourth combination by taking
just the second pair of files. Add the local naming change C to all four
versions. These are forward repair options. None is provided to the
original historical study. Do not call all eight historical releases.

Collect three workloads in their own processes with 1,000 classes and
three methods each. The first is the issue's dynamically created unittest
classes. The second uses the authors' xunit fixture setup pattern in
bench/xunit.py, with fewer classes and generated without exec. The third
contains equal numbers of both. No claim to reproduce the original
hardware or example at full scale.

* For each workload use 16 fresh reference invocations of the 2019 parent
  with its original environment to set a ceiling of 1.5 times its median.
  The maintenance question is whether the new release can recover that
  earlier budget. The code and dependency gap is part of this comparison.
  Treat a relative improvement above 20% over the **2020 installed**
  release as an additional required condition. For sensitivity also assess
  by relative reduction alone. There is no newly observed alarm for the
  2020 experiment.
* Record the 8 combinations in fresh processes on 49 matched blocks per
  workload. Use the [nested decision](grades.md) with a three-block pilot
  on masks 0 through 6, 26 or 13 fresh confirmations, then 20 reserved
  assessment blocks on all eight masks. Include the three-action bundle
  as a reference only. In priority order A is PR 7929, B is PR 7931
  excluding A and C is the local change. Compare execution correctness
  through the entire ordered collection and number of tests. Include
  every timed and missing outcome. Do not retry a vetoed or failed action.
* Repeat the probes, run the two installed test modules touched by PR
  7931 (testing/python/fixtures.py and testing/test_nodes.py),
  testing/test_unittest.py and testing/python/collect.py on the complete
  family. Also measure the two changed modules as shipped with PR 7931.
  Some tests deliberately use private functions changed by the PR.
  Preserve an all-installed-passes rule as primary and separately give
  the losses excluding just the test functions edited by PR 7931. Tests
  tied to an older representation can reject an upstream change.
  Never infer that a maintainer-intended API change is an upstream bug.

Use each source snapshot's testing directory, including support scripts.
Record discovery with each session and use two runs on the installed arm.
A witness is a test passing on both runs without skip or expected failure.
Report unstable cases and non-passes separately. Compare all other
versions to those frozen witnesses, attributing any collection failure
separately. Recheck lost passes with another full session for the
same module, without changing the decision. A late loss includes missing
or altered discovery. Use two distinct fixed hash seeds for these sessions
and one shuffled schedule with seed 7659341 for timings. Provide local
metadata to replace the version file omitted by GitHub. Pin the test
driver and isolated interpreter. Keep a record of environment and test
harness compatibility changes. Use a temporary working directory and a
timeout. Historical programs must only be run on a disposable, trusted
machine. No dependency, test or application source is redistributed.

## Driver checks before scored runs

All variants used for new timings passed an eight-class collection
smoke check on each applicable workload. A development run of the
test modules on the unchanged snapshots with hash seed 91915 exposed
configuration issues. An inner pytest session could inherit the outer
configuration. Constraining the root directory and separating child
temporary directories resolved this problem. Suppressing warnings
interfered with three tests which expect a warning. The final module
driver permits those warnings. The development recheck on the installed
arms found 285 early and 329 later passes. No candidate's module scores
entered these changes. Use the two planned session seeds for the scored
runs. Observe each module twice on **every** arm, so rechecks of losses
require no extra selection. A collection workload only lists tests.
It must not execute even the intentionally failing example in the issue.

## Results

[Archived measurements and summary](../results/fixtures/). Rebuilding
the source trees matched all recorded hashes. Across 1,527 scheduled
invocations, the two test sessions on each reference agreed on its
pass set. In 2019 there were 285 such passes among 295 collected tests.
The six-line transplant lost the same four passes in both runs, all
in testing/test_unittest.py. Four of six new lifecycle probes showed
the wrong calls **even though pytest reported success**. On the class
probe only the test ran. The installed version ran class setup, the
test, then teardown. The parent lost one installed pass and the
plain-class ordering probe. The complementary edit lost 28 passes.

Change C preserved all 285 installed passes and the six lifecycle
probes, with a visible change to fixture names. On the original case,
its median duration fell from 3.183 to 1.269 seconds, meeting the
relative margin on all 13 blocks but the 0.954-second ceiling on just
four. It was rejected. On the 20 additional requests it met both
targets 9 times. For 250, 500, 1,000 and 1,500 classes the counts were
3, 5, 1 and 0 out of 5. A large relative gain alone would give a
different decision.

### 2020, the same three edits under different loads

Each cell below counts matched hits over 20 new requests. The target
includes the workload-specific ceiling. The columns denote production
edits, with zero for installed. The timing nominee is frozen before
examining the independent tests.

|Classes|Ceiling (s)|0|A|B|AB|C|AC|BC|ABC|Nominee|Retained|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|
|unittest|1.558|0|0|20|19|20|20|20|20|B|None|
|Plain xunit|1.988|0|20|19|19|0|18|20|20|A|A|
|Mixed|1.468|0|5|16|20|1|12|17|17|B|None|

Every combination without B preserved all 329 stable installed test
passes. Every combination with B lost exactly nine in both sessions.
All nine are in test functions changed by PR 7931. In the **updated**
test modules the direction reverses. With B, all 200 stable passes of
AB in those modules were preserved. Without B, nine were lost.
All arms preserved the six public probes. Only arms including C changed
the names in the plugin probe. The measured result for A on plain xunit
was 1.440 seconds versus 2.288 for installed on the reserved batch.
The other two workloads each have a timing-confirmed change that would
be rejected by a strict requirement to retain every historical pass.
Both survive when only edited test functions are excluded. That
secondary observation does not reinstate B in either trial.

These checks illustrate why the caller, public behavior and the choice
of test revision all matter. See [the alternative lookup](fixture-index.md)
for an attempt to preserve the historical private interface.

~~~bash
python scripts/fixture_study.py --out results/fixtures --reports results/reports --verify
~~~
