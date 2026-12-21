# Scoring the source experiments

This supplements [the #165760 plan](factorial/PLAN.md), its separate
[output sensitivity](factorial/LINK.md) and [the #162859 plan](powerset/PLAN.md).
Timing matters. The first six builds and part of a seventh in #165760 are
available, including some counts and the expected diagnoses. In #162859
a dry run established that all inputs compile with an unrelated compiler.
The separate CI-binary study had started measuring one input from that
rollup. We had no local source-built subset measurements of #162859 when
this decision rule was recorded. This note clarifies
the evaluation before fitting models. All three source analyses are
exploratory.

## Measured choices

Use the median of three fresh instruction counts for each build and input,
holding all versions and workloads constant except the stated variation.
A state passes if every protected value is at most (1 + tolerance) times
its reference, inclusive. The reference for alerted inputs is the original
parent, even when 20 other members remain present in a decision. For
protected improvements the reference is the whole rollup. Count a comparison
of a state with itself as equality. For a conservative sensitivity use the
maximum count for the candidate and the minimum for a different reference.
This is a range check, without a confidence interpretation. Include a
separate repeat of the bundled build as a diagnostic, outside the decision
set. Always report the minimum number of edits and every state tying that
minimum, with a distinct code for impossible.

Use the original fixed grids. For #162859 additionally transfer the ratio
of the largest integer increase below the service relevance cutoff to
the corresponding archived baseline for each cell. Apply it as an upper
tolerance on the local reference. This includes trade-off inputs when
protected. It is a sensitivity analysis, since local thresholds are
unknown. Report continuous critical tolerances as an aid to interpreting
the grid. These are just the largest proportional excess over all required
inputs for each state, floored at zero.

In #165760, require the three target-specific assembly names under both
i686 targets in the spelling-constrained comparison and report the other
symbol checks separately. The diagnostic checks are grouped error on
lines 6 and 7 with notes for implementations on lines 11, 16 and 21,
successful compilation of the enabled Move fixture, and the path note at
line 20, columns 17 through 22 in the span test. Additionally show what happens when
requiring these three witnesses together with the spelling checks. For
the link sensitivity replace the two hello counts and use the repeat
build of the whole for both pairing and anchoring. For #162859 retain
the rendered documentation test from the original plan.

## Point predictions and decisions

Let P and W denote the measured parent and whole, and X_i the measurement
after applying only i to P. Y_i is W with i removed. For removal set S use

* Constant W.
* W minus the sum over S of (X_i − P).
* W minus the sum over S of (W − Y_i).
* Only where the original rollup has exactly four members, P plus the
  sum over retained members of (X_i − P).

Never refit on held-out measurements. In #165760 use the 11 outcomes with
two or more deletions for all three models. In #162859, removing three
members reproduces one X_i and removing four gives P. Compare all models
on the six **two-deletion** cases. Also report errors over all ten interior
two- or three-deletion cases for models using no X_i. For transparent
error accounting, record all 16 raw predictions and their in-sample status.
Normalize the absolute error by the matching P. For set decisions give
every model the observed W endpoint and, only for #162859, the observed P
endpoint. A constant W remains constant on interior states. Do not give
the models the three-run range check. Supply the same measured functional
passes to every model. Score permissive and restrictive mistakes separately.
For #165760 predictions cover deletions only. No replacement outcome is
used in fitting. Treat the two cases separately.

## Search with measurements in #162859

Compare returning the original parent, removing the member with the most
archived matches within scope (roster tie-break) and the first deletion
found by increasing cardinality (lexicographic order within size). Count
one oracle call per distinct subset evaluated, including the zero-edit
check. Also report how many calls would identify all tied minima by
finishing the first successful cardinality. These are counts within a
replay of a complete table.

For greedy and delta debugging, check zero edits first, then all removals.
If neither succeeds, record the unavailable starting solution without
inferring impossibility. Otherwise start from all removals. Greedily
restore members one at a time, repeating passes until no further
restoration works. For delta debugging test contiguous parts first and
then complements, starting with two parts. Use near-equal sizes with
earlier parts receiving any remainder. On success with a part restart at
two parts. On success with a complement use one fewer part (minimum two).
On failure double the granularity up to singletons. Show all 24 orderings
for both heuristics, including the roster ordering. Cache queries within
one search only. Inspect failures of monotonicity directly on all pairs
differing in one deletion. A locally irreducible set need not minimize
cardinality.
