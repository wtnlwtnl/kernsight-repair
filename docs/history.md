# Replaying reported regressions in their historical direction

This exploratory follow-up was designed after inspecting the first eleven
SWE-Perf trials. Earlier interventions reverse optimisations. Here we test
whether the same decision rule handles revisions that were actually reported
to have slowed down. The issues guide the workloads and the selection of
snapshots. The algorithm does not read issue text or human fix locations.

## Selection before timed runs

We screened the 21 SymPy entries of
[RepoEffi-Bench R2](https://github.com/HaowenYoung/ASE26_EffiHolmes/tree/main/benchmark/repoeffi-bench-r2)
by Yang et al. ([ASE 2026](https://doi.org/10.1145/3832783.3834353)). Four
raw descriptions explicitly use “regression”. Three identify a suspected
introducing commit in the report or comments. Use those three with their
first parents. [14574](https://github.com/sympy/sympy/issues/14574)
reports a recursion error and compares against a version, with no such
commit in the issue text or comments at screening time. Do not infer the
cause from a subsequently published fix. This small, purposeful selection
cannot estimate a population success rate. The snapshots and the summation
benchmark are pinned in the manifest. No measurements on these historical
pairs had been made when fixing this plan.

| Issue | Origin of the revision | Timed API | Check outside the timed region |
|---|---|---|---|
| [14240](https://github.com/sympy/sympy/issues/14240) | Author's bisection to 1c658e00 | TimeSum expression, doit | For all 16 assignments of the four free indices in {1,2}, check the product of two Kronecker deltas divided by 16. Only one matrix in the benchmark is nonzero and its square is I/4. |
| [19200](https://github.com/sympy/sympy/issues/19200) | ASV bisection to a8a3a3b0 | cholesky_solve on the reported symbolic symmetric 3 by 3 system | Substitute positive definite integer matrices and integer right-hand sides from the request seed. Check the solution residual. |
| [19534](https://github.com/sympy/sympy/issues/19534#issuecomment-642812430) | Reporter's before/after comparison around de62108d | series at 0 to order 8 on the reported polynomial | Check coefficients against a separately computed truncated polynomial with floating tolerance. |

No automatic execution of issue text is allowed. Supply the last input as
numeric data and arithmetic operations only. These limited checks tolerate
algebraic representation differences and do not specify all API semantics.
A problem not reproduced or not executable on the current Python version is
still part of the results. The reporter's runtime ratio is not our measurement.

## Decisions

Use the existing release detector (16 warm calls, two high readings,
random switch in [18,22], at most 12 changed calls), fixed seed 314159,
single-thread execution and a new interpreter per call. Python hash and
random seeds vary by request and match across arms. The reference version
is the **first parent**. The later version is the **suspected change**. No
post-hoc optimisation commit is a candidate. Measure the reported computation
only. Use the same ten matched pairs, 20% margin, nine required wins,
1.5 times healthy median limit and ten fresh audit pairs as in the jobs.
Reject a probe early if a functional check fails or two losses make passage
impossible. Do not accept early. For a single invocation set wall limits of
300 seconds for workloads, 1,200 seconds for a separate profile, 60 seconds
for preservation tests. Record a timeout as failure without assigning a
numeric runtime to a censored observation.

Profile one matched request per revision after the detector stops. Intersect
the observed stack frames with production function definitions whose AST
changed between the two versions. Pair by path and qualified name. Score
positive cumulative-time differences at the changed definitions and break
ties by path, qualified name and line. Include new definitions. Omit ambiguous
definitions from the function ranking. No patch label enters this computation.
If a compatible definition exists in the prior version, create a copy of the
current revision with **just that definition** restored. Require identical
argument, decorator and function-kind syntax. If the selected definition
is new or incompatible, restore the corresponding prior file when available.
Check syntax before using the proposal. If there is no valid narrow action,
or the narrow screen fails, try reverting the whole revision. Make at most
two proposals. A failed post-commit check ends the episode with undo.
Report profile evidence and actual scope, never count the known changed
files themselves as a localisation success. This design is motivated by
traffic flowing through unedited functions of edited files in earlier work.

## Preservation guard

A fast reversal can reintroduce a defect. Parse **all** added or modified
top-level test functions in test files changed by the suspected introducing
commit. Keep ordinary, undecorated, zero-argument tests that can be directly
invoked with assertions enabled, comparing function syntax without line
numbers. Record the exclusions. Freeze the newer test modules. Run each in
a separate interpreter on each role, including both endpoints and any
available narrow proposal. Use matching seeds. These tests are never
available for ranking. Only tests that execute and pass on the newer
revision can witness a loss. Report failures, timeouts and import failures
separately. Require a nonempty witness panel and the candidate to retain
**every** witnessed pass before keeping any applied change. The panel is
a final veto on a timing-confirmed action. Distinguish output checks,
preservation vetoes, import incompatibilities, no alert and timing failures.
Preservation on observed checks gives no general correctness guarantee.

The experiment uses only temporary, process-local copies. No historical
revision is written over a developer's tree. Source-level diffs must be
regenerated from matching snapshots. Executing a pinned historic project
still requires a trusted, isolated environment.

## Replay

Use a POSIX filesystem with hard links, the research environment, at least
0.5 GiB free for temporary files and one CPU thread. While the isolated
packages run, avoid other timing-sensitive jobs. Only run the historical code
on a trusted, disposable machine. The worker's environment is minimal. It is
not a sandbox. Older imports receive the same collections.abc compatibility
aliases in both versions. There is no application-code edit for compatibility.

```bash
python scripts/replay_history.py --fetch --check-only
python scripts/replay_history.py --preflight
python scripts/replay_history.py
python scripts/replay_history.py --verify
python scripts/replay_history.py --verify-source
```

The --preflight invocation checks mathematical outputs and suppresses timing
reports. The main script writes one record per completed invocation to a local
journal. --resume reuses every logged request only in its original order with
the same source version and seeds. A completed case produces a gzip ledger.
--verify replays these ledgers without external data or execution of historical
code. --verify-source also rechecks the definition list, test panel, recorded
profile ranking, selected source, edit bytes and changed scope. A profile is
never used for timed evidence. Stored logs exclude source, issue descriptions
and full stdout. Use --out results/history to check archived outcomes once
present. Do not mix local trials into the archived results.

The coefficient input is a [list of arithmetic operations](../manifests/series-input.json)
derived from the numeric expression in the linked report. Each entry refers
only to earlier rows. No report string is evaluated. The symbolic sum uses
the separate pinned upstream benchmark. The test panel has 39, 1 and 22
eligible tests respectively. Three decorated tests from 14240 are excluded.
The single modified test in 19200 is test_inverse. Passing this panel is
particularly weak evidence about changes in matrix-solver semantics.

## Results

The first alarms were at the second changed request on all three histories.
Every narrow candidate passed its ten paired screen calls and ten fresh
confirmation calls. The controller nevertheless restored the installed
binding for all three. This is a purposeful series of reported regressions,
not an estimate of the frequency of these outcomes.

| Issue | Proposed scope | Median paired gain in audit | Current witnesses | Losses with parent | Losses with proposal |
|---|---|---:|---:|---:|---:|
| 14240 | Piecewise module | 99.14% | 39 | 32 | 32 |
| 19200 | _cholesky_solve function | 89.98% | 0 | unavailable | unavailable |
| 19534 | Mul._eval_nseries function | 99.44% | 22 | 16 | 3 |

For 14240, 27 losses on each alternative arise from a shared test-module
import. In the remaining five tests the parent fails five assertions.
The proposed module fails three assertions and raises two other exceptions.
These are observed cases, not 32 distinct defects. A [follow-up](loop-cache.md)
tests a finer intervention at this site. For 19200, the only changed
test fails on the installed version with a TypeError. A zero loss count
on an empty panel is not evidence of preserving behavior. For 19534, the
parent has fourteen assertion failures, one unmet exception expectation and
one timeout. The proposal has two assertion failures and one ValueError.
Counting the one timeout as unknown still leaves substantial behavior loss.

The [archived calls](../results/history) include seeds, measurement order,
recorded profiles, the eligibility panel and individual failure categories.
Source reconstruction on the original archives passed for all three cases.
The [resource record](../results/extra-cpu.jsonl) includes setup, profiling
and functional calls. This experiment took about 79 minutes on one pinned
core. Other work, including a telemetry pass, ran on different cores, so
host contention and request-to-request variance remain possible.
