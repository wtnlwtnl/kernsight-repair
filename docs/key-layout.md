# Does the successful LEFT JOIN change survive another key layout?

## Selection and prediction before running

The two [guarded source studies](guarded-source.md) are complete.
Only the LEFT JOIN intervention passed every check. We then
inspected the later upstream repair
[80511f](https://github.com/sqlite/sqlite/commit/80511f32f7e71062026edd471913ef0455563964).
It tests whether a projected column belongs to the substituted
cursor. G additionally requires a negative column index. It is
a deliberately narrow reconstruction. SQLite
[documents](https://sqlite.org/rowidtable.html) the special
meaning of INTEGER PRIMARY KEY on rowid tables.

Generate 20 new data sets using the earlier filtered view and
its equivalent direct join. Cross all 20 with the same three
column declarations on an ordinary SQLite build.

| Layout | Definition | Prediction |
| --- | --- | --- |
| Alias | a INTEGER PRIMARY KEY | G and Fixed reduce work relative to C |
| Unique index | a INT PRIMARY KEY | G leaves the cost of C, Fixed reduces it |
| No rowid | a INTEGER PRIMARY KEY, table WITHOUT ROWID | G leaves the cost of C, Fixed reduces it |

All keys are positive and distinct. No insertion uses a default
or a null for the key. For this input family the changed storage
does not affect the expected rows. All queries use an explicit
ORDER BY and the exact integer and null check from the prior
experiment. The primary mechanism test is which requests have
**strictly fewer than 80%** of the installed virtual machine
steps on the view query. Separately record equality with the
installed count. Require every request in a layout to match
the corresponding count prediction. An unexpected outcome
is a counterexample to the prediction.

At every layout also apply the original recovery and retention
goals to elapsed time and to operation counts. Keep all
measurements including incomplete runs. A majority in 20
requires 11 hits, with no new confirmation or retry of any
previous decision. Compare the 20 pairs on which G and Fixed
differ in observed retention. No causal effect is attributed
to a specific upstream line. Fixed is a later revision rather
than a single isolated edit.

Use the parent H, installed C, G and the upstream Fixed binary.
Randomize layout order per input and version order per layout
independently. Shuffle Q and P once per input for all 12
bindings. Each execution uses its own database and the same
number of repetitions as before. No edits, tuned flags or
other layouts are allowed. Timing comparisons are descriptive.
The original study already failed to support MIN/MAX on
timings. We have no plan to replace that result.

