# Follow the public package list behind pytest issue 9478

## Motivation and access

A private workload motivated [the issue](https://github.com/pytest-dev/pytest/issues/9478).
Contributors then measured Fedora packages on pytest 6 and 7 and
[reported 933 comparisons](https://github.com/pytest-dev/pytest/issues/9478#issuecomment-1006625473).
A contributor identified [node-semver](https://github.com/pytest-dev/pytest/issues/9478#issuecomment-1007049029)
as a reproducer. The discussion describes a removed cache, its
replacement missing empty hits and the later repair. These are
public leads. The private workload is unavailable.

We have read that table, the discussion and the fix. We have run
the [first](path-cache.md) and [second](refresh.md) protocols on
three constructed layouts and know their timing and test results.
The [third trial](live-path.md) has begun its preflight and test
panels. We have not run its timings or any transfer measurements on
these packages in this study. Its edits P and V and the decision
procedure are fixed. Do not use the outcome of any constructed
layout to choose an action here.

## Freeze the sample

The [table](../results/fedora/timings.tsv) transcribes only the
reported package names and numerical facts, once per package, from
the longer comparison. Omit the duplicate highlighted entries and
the total and average. Some builds involve several commands. The
report does not identify every version, option or dependency. The
data select workloads. Do not count them as fresh measurements.

Use **all 16** highlighted changes strictly over 100 percent.
Eleven other entries equal 100 percent at the printed precision.
In ascending order of reported change, pair each of the 16 to a
different package from among the 285 names beginning with python-
with reported absolute change at most 5 percent. Minimize absolute
difference in old duration, exactly in hundredths of a second, then
package name in ascending character order. Selection is deterministic.
Do not replace failures. [Script](../scripts/fedora_select.py) and
[identifiers](../results/fedora/selection.json) are fixed before
retrieving source distributions. We inspected the resulting list.
The near group is a contrast, not a known no-change sample.

## Transfer and checks

Use the latest stable PyPI version available before 6 January 2022
UTC for each mapped distribution. Document discrepancies in package
or distribution names, versions and archive availability. Prefer the
published source distribution with tests. If tests are missing try the
corresponding upstream tag. Do not choose a different version based
on performance, test count, errors or skips. Preserve source hashes.
Use the original full test directories with no rewriting, individual
test selection or replacement inputs. Suppress packaging-specific
runner flags and optional plugin autoloading uniformly. Record paths,
options, plugin selection and any missing test requirements per package.
Use Python 3.10.22 as in the 614f539 study. Dependencies can be pinned
for compatibility. The historical Fedora builds used Python 3.10.1.
This is a timing transfer to these tests and exact source edits,
not reproduction of their build system or package versions.

Run in a disposable Linux namespace, separate processes and test
trees, no network or system services, one CPU and no administrative
changes. Use upstream Python distributions or prebuilt wheels,
including optional accelerators where available. Do not execute
untrusted build recipes to make an infeasible package appear viable.
If full tests require system integration or a native build that is
not available, record that as an exclusion. Try resolving missing
dependencies and problems with the harness before formal timing.
Record configuration failures. No editing tests or removing failures
to include an otherwise incompatible package.

Reserve up to 90 seconds per preflight on both the parent of 614f539
and the deployed revision. Require exit 0, no collection errors,
at least one passing test, stable identities, order and verdicts across
the two releases. Preserve the actual counts including skips. Use one
fixed hash seed per project to reduce unrelated changes in order. No
timing data from preflight enter the experiment. For every subsequent
invocation compare this signature including the sequence of setup,
call and teardown outcomes. Count failures. No confirmation without
complete fresh control observations. Also require the separate
[global checks](live-path.md) on the same installed trees and
candidate edits, including directory-link changes. A speedup with a
failed output guard cannot justify the candidate.

## A decision on every eligible project

* Two stages are collection and running the tests, including setup
  and teardown. Use summed time for the overall constraint. Also
  report wall time including process launch. No fabricated slowdown.
  Rank P then V, since the issue and earlier profile already implicate
  path resolution and repeated traversal. Keep the ranking identical
  across projects. There is no blind localization claim.
* Preselect one package order and randomized within-block orders from
  seed 94782022. Use the first 16 reference launches to set ceilings,
  21 reference in total, then up to 12 installed. Stop at the first
  two-high alarm. A premature alarm or silence yields no decision.
  Use the same 1.5 multipliers and strict 20 percent saving. The pilot
  on three invocations per binding freezes the nominee and the stage
  map. Test its required contrasts once in 16 new matched invocations
  with at least 12 votes on each. The installed version and all three
  alternatives are available in the record at confirmation. The rule
  is evaluated on the prescribed subset only.
* Keep 20 additional inputs per binding with 11 votes for assessment,
  including the full alternatives even on a missed alarm or rejection.
  Include static D as a fifth assessment binding, the implementation of
  the [upstream cache-hit idea](https://github.com/pytest-dev/pytest/pull/9484)
  at the older revision without any directory shortcut. Report D's
  timing and package outputs alongside its different live-file
  semantics. It cannot serve as a live-file candidate. These are three
  different tasks, replaying installed behavior, repairing for a fixed
  test tree and repairing for changing files.
* Primary outcome is the count among **all 16** high-change packages
  with a returned and independently supported two-stage decision under
  the live requirements. Report each barrier including unavailable
  projects. Show the corresponding count on the other 16. Secondary
  analyses cover complete assignments, job-only support, cost, changes
  in timing, the node-semver example and transfer across test layouts.
  No test of prevalence, paired population effect or success in Fedora.
  These projects share a single regression and edits. Reported short
  runs can have particularly unstable relative changes.

The earlier release comparison and the campaign here concern different
environments, code versions and invocations. Use the historical records
as selection information only. Do not label a package a false positive
simply because its earlier report was stable.


## Implementation choices before the first candidate run

We ran exploratory compatibility checks on parent and installation.
The first sandbox copied each source tree after interpreter startup
but missed negative import caches. We now invalidate those caches
after copying. The tag replaces an incomplete test distribution for
pyelectro (missing Gran_0.dat) and colcon-argcomplete (missing
spell_check.words). Test version pins are unchanged. Discover the
two nonstandard *_tests.py files in missingno explicitly. For dbfread
copy the old [pytest] options from setup.cfg into pytest.ini in the
disposable tree. Preserve the tests even if they fail. Use matching
binary distributions for yarl and uAMQP. The other packages run from
source, including the dotenv entry point. The dependencies, discovery
paths and explicit plugins are in the manifest. No hidden test selection.

One **final qualification** for the frozen configuration runs both
versions on every package, in the recorded order. No prior positive
result is carried forward. This step is the sole inclusion test.
Use the same seed 94782022 for Python hashing throughout to keep test
order comparable. Except for elapsed time and diagnostics, the
experiment checks the same ordered and unordered item digests, setup,
call and teardown reports (including skips and expected failures)
and collection errors against qualification at every launch.
The project order uses a permutation of the 32 names with that seed.
A separate deterministic stream per project, indexed by its name,
supplies each random order of variants.

Each session has the same 90-second ceiling as qualification.
Keep timeouts and runner failures as such. An incomplete time panel
or invalid control prevents a decision. Record an incorrect alternative
with observed times as invalid. Treat collection and test-loop timing
on any completed call as observed, including the time around pytest.main
and the elapsed launch time. Never replace a missing duration with its
timeout. The three- and sixteen-round pilot and confirmation schedules
run only after a timely alarm. Keep all assessment rounds for eligible
workloads, including additional diagnostic bindings.
The word "independent" for this assessment concerns disjoint sessions.
They use the same inputs and operating system and can be autocorrelated.

All timing conclusions are descriptive for these repetitions. The
broad public table cannot establish which projects would have met
these particular thresholds. Library setup, optional features, network
isolation, actual package versions, hash order and platform all differ
from the Fedora measurements. No comparison here establishes the
statistical false alarm rate on unchanged installations.

## Outcomes on the fixed sample

|Barrier|Over 100%|Within 5%|
|---|---:|---:|
|Selected|16|16|
|Both versions qualified|13|12|
|Collected tests in those packages|10,632|798|
|Timely signals|13|2|
|Proposed|8|1|
|Issued|5|0|
|Supported with both stages|4|0|
|Supported complete rules|4|0|

All 4,330 timed sessions had valid observations. Seven packages
failed qualification. We saw native and remote dependencies
(systemd, contextily), a style test (colcon-argcomplete), an
incompatible fixture (dbfread), dependency or platform behavior
(yarl, missingno) and an installation test (jupyter-packaging).
The qualification logs and final exclusion flags precede the
timing panel. The numbered passes and smoke run are compatibility
history. They carry no votes.

Four recommendations for tinycss2, tomli, tomli-w and pathvalidate
survived. All five issued P alone. Colorzero dropped from 13/16 in
confirmation to 4/20 in the last blocks. After the decision, two
more large-change packages had at least 11/20 all-stage hits with
P, bleach and node-semver. For node-semver, P went from 13/16 at the
job target to 10/16 with both stages. This stopped the decision.
It had 15/20 all-stage hits on the unused blocks. Median installed
time fell from 4.301 s to 2.524 s with P. Static D reached 2.078 s.
D met the timing and package checks on nine of the 13, but can
miss new configuration files. It is ineligible under the global
guard. Timing enough workloads cannot repair that defect.

Keyrings-alt was the only proposal from the matched group. PV
obtained 11/16 votes, one short. In assessment, P achieved 11/20
at the job target and 9/20 when protecting execution. V achieved
1/20 with both stages and PV achieved 17/20. A conditional rule
would have been useful for these observed counts. We keep the
initial rejection. This is a retrospective observation on the same
package. It does not validate a detector on unchanged software.

## Replay

[Offline summary](../results/fedora/study.json) and
[package selection](../results/fedora/selection.json) need no
Fedora installation.

~~~sh
python scripts/fedora_select.py --verify
python scripts/fedora_study.py --out results/fedora --verify
python -m pytest tests/test_fedora.py
~~~

For a new experiment use the [historical pytest
sources and modern interpreter](reports.md#compatibility-log-and-execution)
with the default locations. From the main Python 3.12 environment
in a fresh copy, set up the additional locked dependencies in
separate trees. Use Linux x86-64, bubblewrap with unprivileged
namespaces and a free logical CPU. Choose a different CPU if
needed. Earlier compatibility passes are unnecessary.

~~~sh
python scripts/fedora_data.py --fetch
for b in core numeric extra legacy compat console
do
    uv pip install --python runs/report-env/modern/bin/python \
        --no-deps --require-hashes --only-binary :all: \
        --target data/fedora/$b -r manifests/fedora/$b.lock
done
python scripts/fedora_data.py --verify
taskset -c 0 python scripts/fedora_trial.py --qualify --logs runs/fedora/logs
taskset -c 0 python scripts/fedora_trial.py
python scripts/fedora_study.py
~~~

Keep the source, environment and affinity fixed for a trial
resumed with `--resume`. To check the archived source identities
without restarting the study, use the same setup and
`python scripts/fedora_trial.py --out results/fedora --verify-source`.

