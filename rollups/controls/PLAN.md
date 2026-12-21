# All four-PR panels with four compiler changes

Exploratory extension dated 21 December 2026 UTC. The full archive and
projection checks are known, including the inconsistent predictions at
observed endpoints. The CI-binary repetition and the large-rollup source
exercise are in progress. The four-member source exercise on #162859
has a frozen menu and audited source variants, but no source-built
measurements. This extension deliberately includes the two negative
cases. Neither is an independent holdout from archival analysis.

## Include every qualifying panel

Take all complete panels with exactly four members for which each member
changed at least one .rs file under compiler/ according to the same
path feature used in the replay. There are four complete four-member
panels. #166265 includes changes to bootstrap and tests without compiler
.rs changes. Three panels meet the restriction. The original #162859
case has 14 flagged increases, four matched by a single best member,
11 by the union. The present extension adds:

* #164224 with four flagged keys. A single member matches two and the
  union also matches two. Use both coercions configurations and both
  libc configurations, including preceding patches where applicable.
* #166613 with four flagged keys and no member match. Use all four
  include-blob configurations. One member, #166248, was also measured
  as a try build for the motivating example #166230. Keep the versions
  distinct.

Reconstruct all 16 subsets from pinned archives for each experiment
(Rust parent and bundle, rustc-perf, and a pinned backtrace
submodule). Assign A, B, C, D according to each successful roster.
Apply unrolled patches to the original parent, including test edits.
Check exact content against the final rollup and keep source digests.
Prefer single-bit transitions between builds, putting edits with many
dependent crates on infrequently changed bits. Hold the bootstrap and
compiler settings fixed within a case. Rebuild the whole after the
sequence for the same diagnostic as #162859. Choose the last rustc-perf
main-branch revision retrievable as of the recorded whole version date.

## Analysis

Use the measurement design, three runs per input, compiler version
controls and offline command checks of #162859. Keep the original menu
of 18 inputs in that study. No change to its functional and trade-off
checks. Only the cost question on all of each rollup's original alerts
is common to these three cases. No inferences about behavior from a
cost-only pass. Use the four fixed tolerances, the transferred limits,
and the conservative comparison of extremes. Record all configurations,
including any original flag for which the locally built rollup does not
cost more than the locally built parent. Present the counts before
inferring anything about intervention.

Compare the constant, two addition-based models and single-removal
model on all six doubly deleted states in each case. Inspect the exact
minimum and ties for each individual input, their conjunction and the
primary subset where present. Reuse the query accounting and search
baselines of ../DECISIONS.md. Report failures or missing cases. Work in
order #162859, #164224, #166613, retaining available outputs if an
external resource limit interrupts the study.
## Build scope recorded before the first subset build

The two controls require only `check` and `debug` invocations. No
functional witness in either control needs a documentation tool.
On 21 December UTC before collecting any subset builds in these three
cases, we limited the control builds to `x.py build --stage 1 library`,
which produces the compiler and standard library used for the checks.
This avoids compiling, packaging and hashing an unused `rustdoc`
34 times. Each control retains the same bootstrap settings, including
compiler optimization, a separate build per label and the whole-merge
rebuild. We validate the binary inventory. #162859 retains `rustdoc`
for the documentation benchmark and the reexport check.
