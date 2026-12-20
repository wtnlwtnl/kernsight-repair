# Returning to the project named in the first report

## A direct transfer from generated to upstream tests

The author of [pytest 4824](https://github.com/pytest-dev/pytest/issues/4824)
reported a slowdown in setup-only mode on the Chainer suite. The [first
replay](reports.md) and [forward repairs](fixture-index.md) use reduced
collections suggested by a later comment and related examples. The
regression commit is known from the issue discussion. Two name-preserving
edits, D and E, have been written, profiled and tested. Their relative
performance on the small examples is known. Neither has been measured
on the Chainer tree here. No local execution of Chainer has occurred.
This is a purposive follow-up within one issue.

Take **Chainer 5.2.0**, the latest stable version on PyPI before
25 February 2019, the report date. Its tag is
[0765bef](https://github.com/chainer/chainer/tree/0765bef70da1fb2a9f0f8806fe4933f15546a721).
The report does not name the revision used. Use the upstream
tests/chainer_tests directory in its entirety and pytest --setuponly
as reported, with the original project configuration. Preserve the
discovery and setup of every item, including any skip. Do not call
test bodies. The historical CI marker filter would select fewer items.
It is useful for other purposes but does not occur in the command in
the issue. Use CPython 3.9.25 and the historical regression commit and
its immediate parent, as in the index study. The report used 2.7.13
and compared released packages. Keep third-party plugins disabled
and avoid writes to the source tree. Run the old packages in a
disposable Linux namespace with no network. Use one CPU.

## Checking feasibility

Preflight installation and compatibility on the parent before
measuring any candidate. Then do one feasibility launch on the
installed commit before the trial. Preserve failures. If either
takes longer than 450 seconds, narrow the *entire* trial to
tests/chainer_tests/functions_tests, the largest first-level group
by test file count, and repeat preflight. If still over the limit
use functions_tests/math_tests only and disclose the change. This
limit allows at least 40 measurements of a slow binding within
five CPU-hours. No selection by repair success. Record and resolve
setup incompatibilities before measurement, without changing code
in the project or test cases. Stop on unexplained collection failures.

## Frozen comparison

1. Record collection and setup-loop times using hook wrappers. Also
   retain wall time for the pytest invocation. A valid invocation
   must have successful exit, no failed collection, setup or teardown,
   no test calls and the same ordered test identities and outcomes.
   Require each edit also to preserve the ordered fixture names
   observed on the corresponding installed invocation. The previous
   version does not need identical fixture names, as setup registration
   itself changed. Keep the additional compatibility restrictions and
   behavioral checks of the [index study](fixture-index.md).
2. In fresh processes monitor a switch after 23 measured requests
   on the parent. Stop the stream when the usual two-reading trigger
   fires or after 12 installed invocations. The first 16 parent
   launches set the reference. Require a strict saving over 20 percent
   and the usual 1.5 multipliers on the sum and both stages. No early
   or absent trigger may count as a success. In that event report a
   separate diagnostic with the known release marker. Never use a
   profile, pilot or confirmation timing to set the reference.
3. Test D, E, DE and the unedited installation, in that priority
   for edits as before. Use the existing pilot of three fresh matched
   blocks and 16 fresh confirmation blocks with 12 votes required for
   every condition. Stop if the pilot has no nominee. If a singleton
   is proposed only the control and that singleton need confirmation.
   Apply the conditional procedure to collection and setup-loop
   deadlines and compare Fixed and Switch on the same observations.
4. Always run all four variants for 20 new blocks. Assess the frozen
   decision on these invocations, requiring at least 11 votes on
   each condition separately, with output checks. Also report timing
   ratios, exact ceilings, the two individual edits and their union
   for all four assignment choices. Compare with unchanged clocks
   around the entire command. Use a fresh deterministic hash seed per
   block, common across variants, and randomize their order from
   seed 548242019. Archive launch order, timing, outcomes and
   signatures. Resume only on the same build and schedule.

This is a test of transfer to the named project's setup workload.
Repeated launches do not supply new test suites. Setup-only success
cannot establish that the test bodies would pass. It is also possible
for the forward edits to be faster without being strictly necessary
under the contract. The reported break and the repair candidates are
known before the alarm.
## Installation record

The original setup.cfg promotes DeprecationWarning to an error.
The initial parent checks failed in the following order.

* NumPy's import of distutils.msvccompiler failed under the
  setuptools copy of distutils. The second diagnostic launch captured
  the import failure. Use CPython's own distutils throughout.
* The packaging library uses parseString, deprecated in the initial
  pyparsing 3.3.4 environment. There were 54 collection errors and
  48,112 collected items. Pin pyparsing 2.4.7 for this environment.
* The legacy test_get_item module uses np.bool and is discovered
  twice under the project's module and doctest rules. The two
  collection errors under NumPy 1.23.5 left 54,686 items.
  Use NumPy 1.19.5. No changed error filters.

The complete parent directory now yields 55,133 unique item names
with exactly that many passes in each of setup and teardown, and
no test calls. Setup-only mode does not require a CUDA device.
The clock around pytest.main includes merging configuration and
plugin startup. Its two individual intervals begin and end at
pytest_collection and pytest_runtestloop. Additional elapsed time
outside pytest.main includes starting the isolated interpreter
and computing and saving outcome digests. The setup-only marker
is the original report's. We do not count any of these as
55,133 passing test bodies.

## Completed result on the preselected subset

The installed version timed out at the 450 s full-directory
readiness limit. The next group, `tests/chainer_tests/functions_tests`,
passed readiness on both revisions. Its installed launch took
435.94 s including the isolated process. This triggered no further
narrowing. All eight preflight outcomes are [retained](../results/chainer/checks.jsonl).
For two failed dependency checks we replaced diagnostic strings
with their SHA-256 hashes for distribution. The counts, failure
status and eligibility checks are unchanged. The [full-directory
study](chainer-full.md) uses its own limits and only five blocks.
Its results do not enter any count below.

**The first alarm was timely. No recommendation was issued.** After 23 launches
on the parent, the detector fired at the second installed run
(zero-based index 24). The 16 reference launches gave medians
of 20.792 s for collection and 22.149 s for setup and teardown.
The respective limits were 31.188 s and 33.223 s, a total of
64.411 s. The decision clock is the sum of the two intervals.
The clock around pytest.main is reported separately.

The three pilot blocks proposed both edits DE for every choice.
D indexes autouse names and E indexes matching factory definitions.
All functional guards passed. DE met the timing conditions on
**10 of 16** confirmation requests, below the required 12, even
for the whole job alone. The single edits had zero all-stage
hits there. Fixed, Switch and the complete rule all withheld
the proposal. Counting the 12 pilot launches and 64 confirmation
launches gives 76 decision calls.

The [fresh 20-block assessment](../results/chainer/study.json)
favored DE in all four choices. The following cells report
medians in seconds, then hit counts out of 20. Each hit requires
a valid output, the job limit and strictly over 20% saving.
The last three columns additionally constrain the named stages.
The installed program is the comparator. Medians of sums and
sums of medians need not coincide.

|Binding|Collection|Setup and teardown|Sum|Around pytest.main|Job|+ Collection|+ Setup|+ Both|
|---|---:|---:|---:|---:|---:|---:|---:|---:|
|Installed|526.472|30.050|559.451|560.978|—|—|—|—|
|D|430.507|27.932|458.976|460.556|0|0|0|0|
|E|55.314|26.701|82.185|84.016|4|0|4|0|
|DE|25.266|28.913|52.747|54.640|18|18|17|17|

DE had enough later support for the complete proposal. It
still counts as zero issued and zero supported recommendations.
Neither this outcome nor the separate five-block experiment
licenses changing the confirmation threshold after measuring.

All 181 launches (25 monitor, 12 pilot, 64 confirmation, 80 assessment)
had 42,660 distinct, identically ordered items with matching setup
and teardown outcomes. Fixture-name checks matched the installation
on the edited variants. **No test bodies ran.** The 285 stable
tests used for the separate [fixture guards](fixture-index.md)
are from the pytest check, not additional Chainer items. Invocation
elapsed times summed to 47,033.8 seconds, about 13.1 hours. The
experiment used a pinned CPU on a shared machine. The repeated
launches do not give 181 independent regressions.

### Recheck without executing historical packages

~~~sh
python scripts/chainer_study.py --out results/chainer --index results/index --verify
python -m pytest -q tests/test_chainer.py
~~~

The [reader](../scripts/chainer_study.py) replays the alarm, checks
the candidate against the pilot, validates identities and checks
every hit count independently for all four choices. It needs the
stored timings and signatures, not the Chainer checkout.
