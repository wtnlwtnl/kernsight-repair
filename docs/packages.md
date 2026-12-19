# Full-package follow-up with SWE-Perf

[He et al., ICML 2026](https://proceedings.mlr.press/v306/he26y.html)
published [140 tasks and 20 timing records per task](https://huggingface.co/datasets/SWE-Perf/SWE-Perf/tree/6298f128c550e92ac25af17653cf092224046516).
After the function-level experiments we selected **all 20 SymPy tasks**.
This is a pure Python project whose historical releases need no native
compilation. Use the first efficiency test in dataset order for each task,
without timing-based exclusion. We have inspected the metadata, some published
durations, the test sources and the list of touched files. No timings from
new executions have been observed when recording this design. Treat this
extension as exploratory. It is neither an official replay of SWE-Perf nor
a claim about natural production incidents.

## Distinguish the release from the intended edit

The provided base and head commits often differ outside the benchmark's
patch. For five tasks the patch targets multiple Python production files in
the package. For 13 of 20 tasks the endpoint revisions also differ in Python
production files *outside* the patch. These extra files make useful alternative
suspects. The first efficiency test has the same function AST at both endpoints
in 19 of 20 cases. Freeze the base test module and call the same test for both,
including 25205. Two PRs share the same test name and both stay in the analysis.

Each request uses a fresh Python process importing the complete package at the
selected revision. The controller times the execution of the selected test body,
excluding imports, interpreter startup and test selection. Module-level state
is initialized from scratch. No reuse of caches between invocations. For matched
calls use the same Python hash seed and randomized arm order. A functional pass
means that the same upstream assertions execute successfully. There is no
elementwise comparison of intermediate states. Release rollback can undo useful
changes outside this test.

For each pair use the head release as the previous working snapshot and change
the package to base without changing the test. This reverses a published
optimization. Arm the monitor after 16 reference calls. Place the switch at a
uniform index in [18, 22] and stop at the first alarm or after 12 changed calls.
Use the job detector's one-worker special case with a stable workload count.
The alarm needs two consecutive calls exceeding the median reference by a
factor larger than max(1.25, 1 + 4 scaled MAD of reference ratios). A deployment
is observable, its association with a fault is hidden. The evaluation counts an
alarm before deployment as a failure. The upper health limit for verification is
1.5 times the median of the 16 reference calls.

## Interventions

Profile the frozen test separately once on each release using cProfile.
Measure targeted requests outside the profiler. Group by relative package
path and function name, ignoring line-number drift. For the proposed score use
the maximum positive difference in cumulative function seconds in each module
between the current and previous release. Compare with the largest current
cumulative time, the difference of total self times, and static file churn
(added and removed lines). Break ties by ascending path. Restrict candidates
to differing production .py files under sympy, excluding tests and benchmarks.
Omit the labelled patch and test edits from the decision inputs. Evaluate
agreement with *any* file named by the published implementation patch.
This target is an imperfect localization proxy. In addition to the full sample,
report the cases with a choice among two or more changed files, random top-1
expectation conditional on the sizes, the number of ties, and actual benefits.

First restore the highest-ranked differing module in an isolated copy of base.
If the only changed module is selected, test the full earlier release once
instead. Fallback to the full earlier release on a failed screen. Fix this order
before interventions. Use the established gate and ten fresh pairs per screen
and per independent confirmation. No second attempt after a failed confirmation.
Only a timely alarm permits a local change. Route the confirmation requests to
the selected checkout through the live local binding. On an exception, failed
assertion, missing result or failed confirmation, revert the binding.
Execute the full-package alternative also for comparison, even when skipped
by the policy. Score every version pair including undetected changes. Run
the same diagnostic for non-alerting pairs, separately. Run a negative
control with ten fresh unchanged base/base pairs per compatible pair. Use seed
650103 and shuffled case order. Clock or dependency failures remain in the
denominator. Report errors explicitly. Test or runtime incompatibilities can
be diagnosed before the timed run. Any harness changes must be documented.

## Archival sensitivity

For all 140 preselected tasks inspect the published measurements. Use the first
listed test. Pair timings by supplied index only and count how many clear the
20% margin on nine of the first ten and on nine of the remaining ten rows.
Also use the sum over all listed tests within each row as a sensitivity check.
Report incomplete cases. These records were selected using timing evidence.
Their chronological order, pairing and input isolation are not guaranteed.
They provide a descriptive reference only. Do not infer statistical significance,
randomized validation, functional equivalence or a real repair from this split.

### Preflight and runtime

The 1.1-era revisions need aliases from collections.abc for older Python APIs.
The harness supplies these aliases to both arms in the child interpreter. The
first smoke check missed MutableSet. Both 1.1 pairs passed a second check with
that alias. At 25205 the frozen test calls an unavailable System.add_actuators
on head. The timed study includes this compatibility failure. There are no
changes to the test or the released code to make that case work. The observer
sees the package switch and never the labelled file set. All confirmed actions
are private routing decisions between temporary package trees.

Run only on trusted source in an isolated Python 3.12 environment. A fresh
interpreter protects against warmed Python caches. It does not secure execution
of untrusted programs. The downloader accepts only frozen file hashes and
extracts regular package files into a temporary working directory. The reference
test is imported from the base snapshot without running pytest collection hooks.
The subprocess uses a restricted environment and a 120 s timeout per invocation.

```bash
python scripts/published_timings.py --fetch
python scripts/replay_packages.py --fetch --check-only
python scripts/replay_packages.py --preflight
python scripts/replay_packages.py
python scripts/replay_packages.py --verify
```

To resume an interrupted run on the same machine use --resume. Each completed
episode has a separate gzip log. Do not mix output directories across machines
or use the option to discard unfavourable cases. Run the archived data check
from a fresh clone with --verify --out results/packages.

## Observed outcomes

The full run took 5,416 seconds, including interpreter startup. Only test
body time enters the gate. All 20 cases are in [the ledger](../results/packages/packages.json).
The frozen test was executable on 19 pairs. The expected incompatibility at
25205 prevents a measurement. Ten switches triggered an eligible alarm and
none triggered early. Seven local changes passed screen and audit. None of
the 19 unchanged comparisons passed the screen. Report 7/20 across planned
cases, 7/19 across executable pairs, and 7/10 conditional on an alarm.

| Cohort | Scheduled | Executable | Cumulative / current hot / self / churn hits | Uniform expected hits | Timely alarms | Retained |
|---|---:|---:|---:|---:|---:|---:|
| All | 20 | 19 | 15 / 15 / 12 / 10 | 9.91 | 10 | 7 |
| Multiple files | 14 | 13 | 9 / 9 / 6 / 4 | 3.91 | 8 | 5 |
| Has an extra unlabelled file | 13 | 12 | 8 / 8 / 5 / 3 | 2.91 | 7 | 4 |

The ranking counts use all available profiles, including those collected
only for diagnostics after a miss. There was one first-place tie under
self time, resolved lexically, and none under other scores. The cumulative
rule and the current hot spot have equal hit counts, disagreeing on 26036
and 27666. Only eight of the 20 scheduled cases both raise an eligible alarm
and put a labelled file first with the proposed ranking. Of these, six
also retain an intervention. The union-of-labelled-files target is generous
for multi-file patches.

Two single-module restorations survive both batches. In 26935 the policy
undoes one of 13 changed production modules with 42.1% median audit gain.
In 14278 it undoes one of eight with 78.1% gain. The full snapshot also
passes in both. Five other cases need or receive the full version. On the
same measured releases the policy succeeds on the same seven pairs as the
whole-release option, touching **39 vs 58** changed production Python files
summed across those seven cases. This measures scope, not the customer value
of preserved changes or a guarantee about their semantics. Timings for the
two options are separate draws from the same request protocol.

In 25614 the proposed module is one of seven labelled files, yet restoring
it saves 1.5% on audit compared with 53.0% for the release. In 14331 the
labelled file is eighth among 25 and the entire version succeeds. In 25852
the whole package reaches five screen wins and ten audit wins. Reading the
unseen second batch to rescue this case would violate the protocol. The
published timing rows pass both margin counts for ten SymPy tasks, seven
of which also pass locally. Task, machine, warm-up and pairing differences
preclude a direct reproduction claim.

## Follow-up on preservation

After the 20 trials we know which seven options were retained. We have
studied their profile evidence, but have not examined or run a panel of
changed tests for these releases. We will check whether the smaller scopes
have any demonstrable protection. File counts alone cannot establish that.

Take all seven retained cases. For each, use the historical protocol's AST
filter on the difference from the previous working snapshot (head) to the
currently deployed one (base). Freeze every added or modified, synchronous,
undecorated top-level zero-parameter test in a test_ module of a tests
directory in base. Exclude the selected performance test itself. Report
every exclusion. Measure a loss only when the test passes on base. Compare
the retained and full options on the same witnesses with the same seed.
Use 60 seconds per call. A test failure, module-load failure, exception or
timeout is a nonpass. An empty panel means lack of evidence. If both options
use the whole snapshot, use one set of observations for that option. Reuse
the immutable source hashes. Never use these outcomes to change a decision.

Also measure the reciprocal panel, using changed tests from head, as a
separate description of coverage of the other endpoint's requirements.
A head test that already fails on base cannot be witness to a loss of
currently passing behavior. This check is conditional on being retained
and is not part of the pre-timing design.

### Preservation results

| Pair | Current witnesses | Lost by full | Lost by selected | Selection |
|---|---:|---:|---:|---|
| 26940 | 3 | 1 | 1 | full |
| 14331 | 40 | 37 | 37 | full |
| 26546 | 1 | 1 | 1 | full |
| 26935 | 29 | 26 | 1 | one module |
| 25614 | 12 | 7 | 7 | full |
| 14278 | 4 | 3 | 0 | one module |
| 26848 | 4 | 4 | 4 | full |
| Total | 93 | 79 | 51 | |

Of 95 test/release pairs from the currently installed code, 93 passed on that
version (86 distinct test paths with names). Two raised ModuleNotFoundError.
The narrower interventions preserved 28 more test/release pairs, 25 in 26935.
Only 14278 preserved every observed current witness. The single-module option
in 26935 still failed an assertion. Even in 14278 the evidence covers just
four tests. Applying a post hoc veto would retain one of the seven, or one
of the original 20 attempts. This check cannot validate general correctness.
The experiment is conditional on selection and overrepresents changed behavior.

On current witnesses the full and selected options fail 36 and 29 assertions,
respectively. The remaining failures include 28 and 18 test-module import
failures. These count as compatibility losses, not independent logic bugs.
In the opposite direction we excluded two instances of the performance
test. All 60 remaining tests from the earlier snapshot passed on that snapshot,
but only 24 passed on base. None of those 24 were lost by either option.
Do not pool the two directions. See the [per-test ledger](../results/packages/panel.json)
for case, seed, direction and failure class.

```bash
python scripts/package_panel.py --data data/swe
python scripts/package_panel.py --verify-source --data data/swe
python scripts/package_panel.py --out results/packages --verify
```
