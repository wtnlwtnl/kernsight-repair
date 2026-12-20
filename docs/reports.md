# Natural performance changes with software behavior at risk

## Why these cases

This exploratory extension uses **reported slowdowns in the original
direction**. It follows our reverse-optimization experiments, a functional
audit, and the design of a [smaller historical sample](history.md). It precedes
all new executions on the pairs below. We reviewed issue threads, commit
descriptions, edited paths and some diff fragments, including added behavior
tests. We know that maintainers suspected slowdowns. This is a purposeful
case series and cannot estimate prevalence.

We searched public issue discussions with “performance” and “bisect” in
several Python projects. We selected 13 CPU workloads with a linked change,
a concrete example, or enough details to exercise the affected path in
isolation. We included examples that require smaller, analogous inputs. The
set is frozen in the [manifest](../manifests/reports.json) with anchor links,
both commits and checksums. A bisect in a discussion is a hypothesis. No case
requires that this machine reproduce the report. Older or alternative
attributions exist in some threads. Use the named change against its first
parent, including for merge commits. The controller sees the two snapshots
and observed profiles, never the discussion, fix or a file label.

| Project and issue | Operation | Selection and adaptation |
|---|---|---|
| SymPy 11030 | Finite symbolic summation | Same benchmark as 14240 on an earlier 2013 change. Count the shared workload explicitly. |
| SymPy 14673 | First solve of a symmetric 3 by 3 matrix | The comment bisects this exact cold call to PR 14286. The issue title mentions LUsolve. Use the snippet's solve call. |
| SymPy 14674 | Equations for a spring with damping | Use the one-particle repro. Issue 15416 cites the same change. |
| SymPy 14675 | Solve a general symbolic 3 by 3 system | First call in the comment, change identified there. |
| SymPy 19199a | Square the mass matrix of a pendulum on a cart | Nine links as reported. Build the model using the mechanics API without a simulator. |
| SymPy 19199b | Invert that type of matrix | Two links, a different change from the same PR. |
| SymPy 20234 | Bareiss determinant for the (4,5) ASV input | Four by four submatrix, first five eligible symbolic positions per [benchmark](https://github.com/sympy/sympy_benchmarks/blob/3a6f8897c0837c628a0cdb8a20663638b5de53ed/benchmarks/solve.py). |
| SymPy 21521 | Differentiate the reported expression | Use the bisection to c8d0c541 in the thread. Keep construction outside the timer. |
| pytest 4824 | Collect dynamically created unittest classes | Reproducer from the last comment. Use 1,000 classes with three methods each. The [bisection](https://github.com/pytest-dev/pytest/issues/4824#issuecomment-537824835) is earlier in the thread. |
| pytest 6492 | Fixture setup with many implicit dependencies | Controlled analogue of the autouse interaction. Use 16 autouse function fixtures and 200 tests. No Django application. |
| pytest 9478 | Repeated path lookup during test runs | Model the reported plugin lookup path with 400 parametrized tests under nested directories. No external project's code. |
| pytest 12608 | Process skipped tests from a session fixture | 200 parametrizations in the same call pattern, down from 1,000. |
| xarray 7516 | Dataset.where with a one-dimensional lazy mask | Preserve 10,000 elements and chunks of 10. Replace uninitialized data by deterministic values and the distributed client by a local synchronous scheduler. |

The workloads use CPU only. Numeric checks may vary by the request seed.
The number of issues, commits, distinct workloads and projects are different
denominators. The two pendulum operations have related code. The repeated
sum workload is not a new independent project. No original reporter's timing
is a measurement in this study.

## Procedure

Freeze compatibility fixes during an endpoint preflight, before collecting
timings. Include failed attempts in the census. Use isolated processes and
environment-specific, pinned Python dependencies. Require a functional check
of the target operation for each process. Time the requested operation only,
including collection and execution for pytest, and the where call for xarray.
Resolve lazy results for correctness outside the timed region. Start with
16 reference calls. Use a fixed seed of 713421, shuffled case order, and a
random switch between calls indexed 18 and 22. Use the [same release
alarm](packages.md), two successive slow calls, a window of 12 changed calls
and a health limit at 1.5 times the reference median. Record premature,
absent and timely decisions. A timeout or failed reference call does not
receive a made-up duration.

At a timely alarm profile the installed version and its parent separately,
with one matched workload. Use excess cumulative time intersected with
changed definitions as in the historical experiment. The following creates
a two-switch action family from actual code. Keep the first-ranked changed
definition when a two-way syntax-checked transplant is possible. Otherwise
use that file. With no such profile hit, take the changed, mutually available
production file with the largest positive increase in cumulative time at
one function, breaking ties by path. Fall back to the prior release if the
split cannot be constructed. Use only differing production Python files,
never changes in tests to rank code.

* A restores the selected definition or module in the installed checkout.
* B uses the previous checkout but transplants the newly installed version
  of A into it. It reverses the rest of the changes, which can be numerous.
* AB is the previous checkout. If only one unit changes or either constructed
  arm is an identity at the level of executable Python syntax, collapse to
  a two-arm comparison against the previous checkout. Never take credit
  for isolating one component on these cases.

The unit of selection is a bundle. An intervention such as B may be broad
even when inclusion-minimal among the available actions. Also report numbers
of changed production files and edited lines. These are descriptive scope
measures. We do not claim each reverted line is necessary.

Use the same [matched test](minimal.md) at job level only, with a strict 20%
reduction and the fixed absolute bound. Use a first batch of ten requests.
Give the A singleton priority, then B, then AB. A single-switch release has
just the one nonempty action. All its output checks must pass. A two-switch
pair requires both smaller, output-valid arms to miss on the same request.
Allow no fallback after a failed confirmation. If admitted, route a private
dispatch binding to the candidate and confirm on ten new requests. A failed
candidate evaluation is a veto. A failed installed arm invalidates comparison
on that request. Keep any timeout in the record. Fresh processes and hash
seeds address some cache effects but do not create independent workloads.

For timely cases record a complete first and second batch, then another
20 matched blocks **only for assessment**, including alternatives skipped
by the decision. Run the configurations in uniform random order. The
larger observation budget permits simultaneous comparison to always
checking the whole parent, applying the highest-ranked change alone,
smallest passing and reducing from the parent. The non-selected policies
use the same observations and never change live bindings. Require the
same mathematical or application-specific checks on every arm. Assessment
requires all output checks, and meeting both timing conditions on more
than 10 requests. Use the same independent definition of minimality over
the materialized family. Report the absolute and relative latency changes.

## Functionality outside the timed operation

For SymPy use the historical panel of changed, ordinary, argument-free,
undecorated module-level tests from the installed revision. Audit their
sources first. Report the eligible, excluded and passing counts. Use the
same tests for every arm and treat import failures as incompatibilities.
For pytest, where changed tests use framework fixtures or are absent, use
separate, hand-written behavior checks on initialization order, fixture
teardown under parametrization, path-dependent configuration, and skip
reason propagation, respectively. For xarray use the mixed-dimension
requirement from PR 6690. These focused checks are motivated by the
changes and are not a held-out general test suite. No timing is accepted
as a substitute for passing them. Count only passes on the installed version
as witnesses. For a deployable result require at least one and zero losses
on them. Apply this veto only after the proposed action and timing audit,
with no reselection. Report the performance-only decision as well. The
20-block reference is descriptive and cannot undo or rescue an action.

No aggregate test treats the cases as independent. Publish failures,
reconstruction rules, input identities, per-arm durations, functional
outcomes and the observed live route. Keep third-party source code outside
the evidence archive. Require a trusted, disposable environment to execute
the pinned versions. This is a local evaluation without a production switch.

## Compatibility log and execution

All 26 endpoint operations passed functional preflight. No runtimes were
returned by this mode. The 2013 code contains Python 2 tuple parameters.
Following its [Python 3 build script](https://github.com/sympy/sympy/blob/5740e151276922287ef2cb0029c0d50ab631a45f/bin/use2to3),
we use the CPython 3.12 standard lib2to3 on package Python files except the
bundled mpmath and the dedicated Python 2.5 parser. Shared files receive the
same conversion in both trees. We omit doctest text conversion. The converted
sources, dependency versions and chosen Python can affect results.

The first 4.x pytest check lacked pkg_resources. After supplying setuptools
the installed attrs had removed convert. The 5.x and later archives also
lacked their build-time version module. Use the [frozen packages](../manifests/report-env)
including attrs 19.1 and setuptools 75.8.2 for the old pair of cases. Supply
the same series metadata on both sides in memory in the child, without
modifying application code. Disable third-party plugin auto-discovery and
the pytest file cache. Neither pytest version is installed into its respective
child environment. The xarray driver uses Dask with the synchronous scheduler
and NumPy 1.23.5. The pendulum implementation uses the planar model described
in [PyDy](https://github.com/pydy/pydy/blob/master/pydy/models.py). Its
check reconstructs mass matrices from the weighted inner products of particle
velocity Jacobians at two independently drawn sets of quarter turns. The
derivative uses a 103-node [arithmetic graph](../manifests/diff-input.json)
of the public input and checks three finite differences. These finite checks
are incomplete mathematical oracles. The case called lu uses solve as in
the linked comment. The programs in upstream threads are not executed.

Review and run only on a disposable, trusted POSIX machine. Historical code
runs with the same OS permissions as the operator. The isolated environment
does not secure arbitrary code. Reading archived observations with --verify
does not import downloaded packages. A full run can take hours. The journal
supports --resume on the same setup after an interruption. The measurement
timeout is 300 seconds, a separate profile gets 1,200 seconds and each
additional behavior check gets 60 seconds. A failed or missing timing invalidates
that comparison. Only a fully successful measured arm can be retained.

Use the main CPython 3.12 environment to coordinate, with uv for small,
version-specific children. Create the following virtual environments only
in a fresh directory. The uv command can install the selected interpreters.

```bash
for pair in legacy:3.8.20 old:3.9.25 modern:3.10.22 array:3.10.22
do
    name=${pair%:*}
    folder=runs/report-env/$name
    uv venv --no-project --python "${pair#*:}" "$folder"
    uv pip install --python "$folder/bin/python" -r "manifests/report-env/$name.txt"
done
python scripts/report_data.py --fetch --envs runs/report-env --review
python scripts/report_calls.py
python scripts/replay_reports.py
python scripts/replay_reports.py --verify-source
python scripts/replay_reports.py --out results/reports --verify
```

`--verify-source` checks the frozen checkout bytes, inventory, eligible tests,
profile-derived proposal, complementary edit hashes and timing decisions. It
does not re-time the program. Use the same source extraction toolchain. When
a split cannot be made, the focus policy also has only the parent available.
Assessment is always on independent process calls with new hash seeds. Many
calls reuse the reported mathematical input. Distinct processes are not
independent repository changes or necessarily independent noise samples.

## Original-direction results

[All 13 histories, calls and decisions](../results/reports/). There are
12 issue numbers in three repositories. The 13 workloads produced 1,955
calls including profiles and behavior checks. None stopped during
monitoring or fired early. Eleven fired after the switch. Bareiss and
fixtures stayed silent. Six of the eleven admitted a complementary split.
There were 77 eligible behavior checks across the alerted workloads, all
passing on their respective installations, and one exclusion. These
counts include focused probes. The archives also enumerate eligible
tests in cases that never reached an intervention.

The table follows the **joint** policy. A denotes the profile-based
restoration, P the entire parent. Numbers under Screen and Confirm are
the qualifying votes out of 10 per batch, with 9 required. The final
three numerical columns give median installed and candidate latency
in milliseconds and timing hits on 20 independent assessment calls.
For an empty choice, show P as a diagnostic only in those three
columns. No choice was revised using assessment.

|Workload|Choice|Screen|Confirm|Installed|Candidate|Hits|First behavioral gate|
|---|---|---:|---:|---:|---:|---:|---|
|classes|A|10|10|2,633.28|614.42|20|Retained on one check|
|lu|A|9|10|543.63|378.36|18|Lost 1 of 1|
|inverse|P|10|10|42,351.59|5,236.56|19|Lost 2 of 8|
|spring|None|–|–|30.57|11.92|20|No decision|
|solve|P|10|10|734.45|208.28|19|No witness|
|sum|P|9|8|4,482.45|70.42|20|Timing rejection|
|diff|A|10|10|3,960.76|209.07|20|Lost 1 of 2|
|square|P|10|10|142,518.43|55.07|20|Lost 3 of 13|
|where|None|–|–|607.07|135.64|19|No decision|
|skip|None|–|–|490.58|210.19|20|No decision|
|paths|A|10|10|1,054.58|394.07|19|Retained on one check|

Seven actions passed timing confirmation and also had majority support
on new inputs. Four lost a pass and one had no eligible witness. Two
passed the initial gate, reverting six and one lines, respectively.
Neither decision licenses deployment. The
[expanded classes audit](fixtures.md) later found four lost stable
passes and silent fixture failures. The second edit reinstates a
process-wide cache of bound plugin-manager calls. The
[commit](https://github.com/pytest-dev/pytest/commit/614f5394b50ac88b7aa4e97b43acb08aca383d95)
explicitly removed that cache to allow managers to be reclaimed.
The [expanded lifetime audit](path-cache.md) found 128 of 160 managers
still alive after two collections on the fast rollback. A forward edit
released them all and improved timing in three static directory layouts.

The separate-witness and focus policies give the same retained set.
Smallest-passing and reduction both retain a third action, the parent
on skip. Its two smaller transplants returned no valid observations.
Their failure is insufficient evidence of timing necessity. Whole
rollback retains two actions. The parent on paths reverses an
unnecessary additional change, and skip has the same missing evidence.
This panel does not test optional local deadlines. It explains why
both timing and the choice of behavior checks matter in real code.

### Execution notes

The run spanned two environment restarts during square. At the second
interruption the first 45 calls of that case were in its journal.
The first interruption fell after call 29. Completed requests were
reused in order with matching source and environment checks. An
unfinished request contributes no duration. End to end it took about
5 hours 13 minutes including interruptions, from 21:57 UTC on
19 December to 03:10 UTC on 20 December 2026. Only the final resumed
interval has a complete process cost record (7,727 s). These records
do not establish stationarity across intervals.

The original command-line verifier compared the tuple of miss counts
to its serialized JSON list. The [compatibility record](../manifests/reports-replay.json)
identifies the recording and corrected reader hashes. The reader
compares the final summary in JSON form and rejects changed values.
No timing, action, split or assessment changed. Rechecking the
original sources additionally rebuilds the two trees and edits
for every case.
