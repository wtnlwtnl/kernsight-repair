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


## Results

All [480 launches](../results/guarded/layout.json) returned the
expected counts and checksums. The virtual-machine step predictions
held on **every** input. The numbers here are observations on
twenty matched generated tables, not twenty regressions.
The ratio is the median of paired C times divided by the
alternative's time on Q. Retention requires all of recovery,
the Q limit and the P limit.

|Layout|G step savings >20%|G steps = C|Fixed step savings >20%|G time ratio|Fixed time ratio|G retention|Fixed retention|
|---|---:|---:|---:|---:|---:|---:|---:|
|Alias|20|0|20|321.36|342.93|16|14|
|Unique index|0|20|20|1.01|326.77|0|15|
|No rowid|0|20|20|1.01|323.23|0|17|

On the alias layout, 13 requests met retention under both
alternatives, three under G alone, one under Fixed alone and
three under neither. No other layout had a request meeting
retention under G. On the index and no-rowid layouts, 15
and 17 requests respectively met retention under Fixed alone.
All 20 per layout met retention by operation counts on Fixed,
as did the 20 on the alias layout using G.

Merely changing **INTEGER** to **INT** eliminates the benefit
of the specialized patch on this family, while leaving all of
the measured query results unchanged. This is an observable
domain boundary. A passing batch cannot be carried over to a
different schema simply because that schema admits the same keys.
The result gives no confidence statement about a new database.

## Reproduction

Build the versions as in [the preceding protocol](guarded-source.md).
The new study reuses their binaries and the study metadata.
Use a single CPU for new measurements. The second command checks
the schedule, exact outputs and metrics from the archived
[per-operation measurements](../results/guarded/layout.jsonl.gz).

~~~sh
taskset -c 0 python scripts/key_layout.py
python scripts/key_layout.py --out results/guarded --verify
~~~

