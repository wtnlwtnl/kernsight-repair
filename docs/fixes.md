# Checking a local repair against the maintainer's change

## Scope and chronology

We selected the two cases in the [three-case study](history.md) that had
passing changed tests on the installed revision, a verified timing benefit,
and at least one compatibility loss. We have seen all the original results.
Issue 19200 had no passing witness and remains in the earlier denominator.
The following is a case comparison. It cannot estimate developer success,
automated repair rates, or performance on unseen repositories.

For 14240 the [local cache](loop-cache.md) and its original follow-up were
fixed before we inspected the merged changes for this comparison.
For 19534 we inspected its data, current implementation, failures,
branch outcomes and execution times on one development hash seed (33541292).
A programmer chose the two templates. The test here is if they address
more than the timing of a reported example. We have now read both later
patches and their added tests. The tests and selection of cases are known.
No fresh comparative trial, patched compatibility result or execution of
either new maintainer test informed this protocol.

* [SymPy 14240](https://github.com/sympy/sympy/issues/14240) was addressed
  by [PR 14682](https://github.com/sympy/sympy/pull/14682). The hotspot
  is Piecewise.eval. The upstream change targets piecewise_fold, which
  can generate work for it. A represents reuse across repeated conditions.
  B backports the maintainer's change to group expressions with common
  conditions before combinations are formed. AB uses both. The early
  version of sift lacks a keyword argument used by the later edit.
  Bring that helper definition too and report the dependency. A naive
  backport of just one definition is checked separately.
* [SymPy 19534](https://github.com/sympy/sympy/issues/19534) was addressed
  by [PR 19537](https://github.com/sympy/sympy/pull/19537). The changed
  line calls cancel before deciding to attach an order term to a series.
  The profiler led to the same method. A attempts to show the residual is
  nonzero before calling cancel. B is the maintainer's replacement of cancel
  by expand. They edit the same predicate, so either change can be nominated
  but they cannot be combined. Also time the
  [caller workaround](https://github.com/sympy/sympy/issues/19534#issuecomment-643094304)
  of expanding the entire expression before the call. Include that expansion
  in the timer. It supplies no edit to the library and cannot be nominated.

The [manifest](../manifests/fixes.json) pins both PR base and head archives.
In both cases the original installed target definition and PR base definition
have identical source lines. Check before transplant. A function backport
can still depend on surrounding code. Run the maintainer's added test on the
actual PR head too. Do not represent the backport as testing a complete
current release.

### The guard for 19534

The original expression gave 119 comparisons on the development seed.
For 59 the residual was already zero. Direct non-identity, expansion,
expansion followed by cancellation, and the original check disagreed on
internal decisions despite all satisfying the numeric coefficient check.
The two slowest original calls together accounted for about 25 of the
27 seconds in an instrumented run. A quick point evaluation gave 15
nonzero witnesses. One changed a branch previously classified as zero.
The final development version requires at least 32 nodes. On the same
request it short-circuited 14 comparisons, consistent with all original
branch results. A short uninstrumented development trial took 0.32 seconds,
near the original 0.322 second limit. This is purposeful specialization
and a selected threshold. Results on this seed are excluded. No claim
of independently discovering the published solution is made.

Let the difference be a commuting polynomial in one variable, with
rational coefficients, at most one constant square root of a small
positive integer d, and finite float literals interpreted as the exact
rationals they store. Evaluate it at one using those rationals. A nonzero
rational, or an expression a + b sqrt(d) with rational a and b whose
squares satisfy a² ≠ d b², proves that the polynomial is not identically
zero in this arithmetic. Equality would imply equal squared expressions.
Do not infer identity from a zero evaluation. Fall back to the installed
operation for a missing witness. Restrict input size, literal size and
powers. Skip the guard on exact-only expressions. No generated candidate
is executed by the preview function.

This argument concerns a mathematical model of the stored expression.
It cannot prove agreement with floating-point simplification, assumptions
in a symbolic algebra package, or public output behavior. Validate the
eight numeric coefficients and **also** compare complete structural
representations and order terms. Differences are observable even when
the scalar tests agree. Test the shortcut against an exact independent
evaluation on generated polynomial examples, plus cases that must fall back.

## Matched evaluation

Use new seeds from 6140743. Use fresh interpreters, the installed revision,
and A, B and the fourth configuration described above. Randomize these
four roles for each shared request. Retain the original limit of 1.5
times the previous warm median and the strict 20% improvement condition.
Compare alternatives directly against the original installed implementation.
Do not reuse its historical timings for these contrasts.

* For each case run 16 new blocks of the reported operation, with its
  original numeric checks. Use three pilot and thirteen confirmation
  blocks, joint support and 10 of 13 on the nominee. A has priority
  over B among singletons. The caller workaround has no priority. Report
  the same evidence on the other versions descriptively. They cannot
  rescue a failure or substitute for the nominee.
* For each patch run all 39 or 22 current witnesses with the same seed
  as a fresh installed check. Use the installed code for the caller-only
  workaround. Report in-test and import failures separately. Keep an action
  only with all earlier witnesses reproducible and kept. Apply another
  veto for a difference in the structural representation or order term on
  the series calls in confirmation. Do not treat the later tests as
  available to this decision.
* Freeze decisions before twenty new matched variant requests. For 14240
  use the same variant generator as the loop study with new seeds. For
  19534 change the variable name and uniformly choose one of the scale
  factors 1/4, 1/2, 1, 2 and 4 for that variable. Independently adjust
  coefficient i by the i-th power of that factor. Assess majority timing,
  output checks and any difference from the original expression's result
  on that same input. Report each member, not only winners.
* Finally run the added regression test from the respective PR on the
  original, the new patch, the backport, the composition where defined,
  and the unmodified PR head. Use the full test module including its
  original imports. Distinguish a load failure, an assertion failure,
  an exception and a resource stop. These tests may expect the change to
  improve behavior compared to the original. Failure on such a test is
  evidence about issue resolution, distinct from losing a previously
  passing witness. Report this result even when it contradicts the timing
  and the earlier tests.

Use a Linux address space ceiling of 1 GiB per sandboxed child process.
A long Cartesian product in a test must not exhaust the machine. Allow
up to 300 s per measured call, 60 s per older witness and 180 s per
maintainer test. Preserve errors and timeouts. Do not impute timings or
count missing subset evidence as a miss. A resource limit cannot secure
untrusted code. Use only trusted pinned sources in a disposable environment.
Timings describe CPU experiments with finite examples. A local recommendation
is subject to code review. No patch is applied to the upstream project.
