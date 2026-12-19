# A forward fix after a fast rollback broke behavior

## Hypothesis and selection

This is an exploratory case study of [SymPy 14240](history.md). The
historical test froze 39 passing changed tests. Returning the old module
was fast but lost 32, including 27 failures during module import. We
inspected the two revisions, the profile of the regression and the test
failures before designing this alternative. The trial cannot establish a
general repair rate or the novelty of memoization.

The largest measured increase in a changed definition was in Piecewise.eval.
The new program canonicalizes a condition for each expression-condition
pair. Distinct expressions can have identical conditions. Can the release
keep computing the new result but reuse that part of the work?

In exploratory one-request checks with seed 12457395 we tried deleting the
new conditional, caching the conversion expression, caching the containing
method, factoring and caching the condition transformation, and combining
both caches. All five passed the summation result check. The method-only
cache still took about 125 s. The extracted transformation took about 1 s,
close to both caches together. Select only the extracted transformation.
These rough checks occurred alongside other work and are excluded from all
reported comparisons. No candidate preservation panel had been run when
fixing this follow-up.

MemoizeIt by Della Toffola et al. ([OOPSLA 2015](https://doi.org/10.1145/2814270.2814290))
already identifies redundant computations by comparing the inputs and
outputs of method calls. We use function-level caching as an ablation,
without claiming to reproduce their analyzer. We are testing a more local
cache following a concrete rollback failure. A person selected the program
pattern and reviewed the extraction assumptions.

## Action and boundaries

Use a single loop emitting tuples into a list, with one derived expression
and a preceding conditional. Extract the computation of that expression.
Require a single input element, no free function locals, no escaping control
flow and no explicit output-list mutation within the computation. Use a
bounded 128-entry least-recently-used cache with typed keys. All other
arguments, public methods and module exports of the installed program stay
in place. Code preview must be inert and refuse an ambiguous match.

This syntactic filter cannot prove purity. It requires review of mutation,
hashing, object identity and hidden state. In this experiment symbolic
conditions are immutable and processes isolated. No cross-request state
is assumed. The in-memory cache lives only for the process. Do not install
this patch into an arbitrary service. A user-facing preview is not permission
to execute a source tree. This is a separate repair template, not a new
member of the original two-bundle action family. It receives no credit
towards earlier studies.

## Independent measurements

Use a fresh interpreter for each invocation and seed 883091 to draw
request seeds, distinct from design checks. Adopt the previously observed
reference median and 1.5 multiplier. Keep the 20% paired margin. Randomize
arm order in each block. Reject on an invalid result, missing measurement
or timeout. Do not replace censored times by numeric values.

- On the original summation, run 13 fresh blocks with the unchanged
  installed version, the extracted cache and an ablation that simply drops
  the new conditional. For the first three blocks also run a whole-method
  cache. Require the extracted version to win ten of thirteen blocks with
  valid outputs every time. The method and deletion arms cannot replace
  the selected repair. They are diagnostics only.
- Check all 39 changed tests against the extracted cache and the deletion.
  Report any losses, separately for import errors and in-test failures.
  Require that every witness remains passing for a retained repair.
- Assess the selected repair on 20 unused, seeded algebraic variants. Vary
  the four external index names and the overall scaling of the four matrix
  entries by a common integer factor chosen from 1 through 4. The expected
  product scales by the fourth power. Check the same sixteen assignments,
  comparing against the independent rational result. Time the original
  parent, installed and repaired versions, marking any unsupported input.
  Report paired target counts, medians and any failures. These are related
  inputs to the same benchmark. They are not independent bug reports.
- Separately compare the installed and patched symbolic results for
  repeated, overlapping, nested and disjoint conditions, including changing
  expression bodies with fixed conditions. Use deterministic expressions
  over free symbols, an integer grid and structural representations. Report
  differences or exceptions. This is bounded evidence about observable
  behavior. Neither formal equivalence nor removal of all regression risk
  follows.

Preserve outcomes even on a rejected patch. A patch that restores the target
and loses no observed behavior is a candidate for code review. It has not
been reviewed by the upstream project.

## Reproduction

With the original history data and dependencies ready, use these commands.
The third one checks sources as well as replaying the decisions. For an
interrupted measurement append `--resume` on the same machine. Separate
Python processes isolate module state, not host files or permissions.
Use a trusted, disposable system.

```bash
python scripts/loop_trial.py --preflight
python scripts/loop_trial.py
python scripts/loop_trial.py --verify-source
```

The pilot case and health limit come from the [three-case run](../results/history).
To use your own independently recreated history add
`--history runs/history`. The script checks for the recorded motivating
failure. If that failure does not recur the premise has changed and the
case follow-up should be reported as inapplicable to that fresh run.

## What the forward alternative recovered

[Trial summary](../results/loop/loop.json) and
[222 individual measurements and checks](../results/loop/loop.json.gz).
Median times in seconds refer to the timed summation only. The preceding
version supplied the ceiling of 1.5151 s. The qualifying counts below
require a valid result, that ceiling and the relative margin.

|Alternative|Original calls meeting both|Installed median|Alternative median|Current tests passing|
|---|---:|---:|---:|---:|
|Extract and cache the condition|13/13|117.411|1.018|39/39|
|Delete the condition update|13/13|117.411|1.126|36/39|
|Cache the containing method|0/3|108.545|115.645|Unmeasured|

Both the deletion and the extraction passed the extra 320 symbolic
examples, including 2,880 value checks. Only the changed test panel
separated them. The deletion lost three assertions. On the twenty
related inputs held out from selection the extracted version met both
timing conditions twenty times, with median 1.185 s against 135.235 s
installed and 1.100 s on the parent. These timings are unadjusted for
other jobs on this host. The complete study took 5,039 s on one CPU.

The contrast identifies a reviewable, local forward alternative after
a broad rollback failed compatibility. It depended on inspecting a single
failure. A new test from the upstream fix may still expose missing
behavior. See the [independent maintainer comparison](fixes.md).
