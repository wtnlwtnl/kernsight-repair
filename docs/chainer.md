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
