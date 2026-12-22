# Can a borrowed chain retain the documentation in Rust #162859?

[Protocol](PLAN.md) · [Original 16 combinations](../../powerset/README.md) ·
[Borrow](borrow.patch) · [Tail](tail.patch) · [Input manifest](inputs.json) ·
[Build and test](evaluate.py) · [Calculations](../../src/reexport_results.py)

The measured choice depends on the workloads being protected.
The two members matching the most alerts, B and C, each match four.
They match different inputs. Protect only C's four at a 0.2% cap
and the unchanged merge is feasible. Include B's four and the least
change in the subset grid is to remove B. That also loses the middle
fragment in the documentation test. See [the checklist
analysis](../../powerset/results/protection.csv). This is the
motivation for retaining B and changing its implementation.

## Edits

In [PR #162543](https://github.com/rust-lang/rust/pull/162543),
the resolver starts keeping intermediate reexports. We change the
storage and append operations. The patches are based on Rust source
and distributed with [its MIT terms](../RUST-LICENSE-MIT.txt).

* The ordinary path already has a query result for all children of
  a module. Borrow takes a slice of a child's chain. The compiler
  enforces that the query context outlives the resolver's arena.
  For potentially short-lived ambiguous children, the edit copies
  every nonempty primary chain into the arena as before. The
  alternate declaration keeps its original treatment.
* Tail keeps the order of local imports, suppresses an empty append
  and uses the slice extension method of `SmallVec` for a nonempty
  external tail. This retains the ability to grow beyond two items.
* The joint candidate is called `together` in the tables. The build
  checks that [the transformations](rewrite.py) commute. It verifies
  both patch files against the original source, and checks the whole
  compiler tree before and after each build. The edited compilers stay
  outside the set of 16 combinations in the subset exercise.

## What the behavioral checks cover

The [examples](../../src/reexport_cases.py) supplement Rust's test
for issue [#81893](https://github.com/rust-lang/rust/issues/81893).
The upstream example has three crates, each adding one documentation
fragment. Its output must list one type with the right link and all
three fragments. In the new cases, from zero to six intermediate
crates reexport a type directly or under successive aliases. We also
compile two providers of an ambiguous glob import in both declaration
orders, with and without explicit resolution. The 14 programs need
52 compiler or documentation invocations per version. The inputs
were tried first on the unrelated #165760 merged toolchain to check
the harness. That trial does not enter these tables.

We check the generated link and text of each summary and compare
the exit status and stdout and stderr hashes of each step with the
corresponding steps on W. We retain the full page digest for audit.
HTML bytes outside the item table may contain other details, so we
do not require page byte equality. Expected compiler errors in the
ambiguous examples count as successes only when they occur on the
last step. A passing set of examples does not establish correctness
of other diagnostics or arbitrary code.

## Build correction before measurement

The first [implementation of Borrow](https://github.com/wtnlwtnl/kernsight-repair/blob/1efd9a7/rollups/repair/reexports/borrow.patch)
did not compile in the combined build. Rust rejected the lifetime in
four helpers taking generic `AsRef` or `AsMut` arguments (E0478 and the
corresponding method calls). We added the same `'tcx: 'ra` bound to
those four functions and regenerated the source digests. The compiler
still checks that every referenced slice lives long enough. No unsafe
conversion is involved. At this point only the two unmodified reference
versions had built. No instruction profiles of any edit or documentation
probe results from this trial were available. The workload menu, Tail
patch, tests and acceptance criteria did not change.

## Results at the prespecified limit

Every edit preserved the behavior in the upstream example as well as
all ten new documentation cases and the four import checks. Removing
B still generated all ten pages, with the correct text in only two,
the ones with no intermediate crate. In the deepest direct and renamed
examples the deletion shows `step7 origin` instead of all eight
fragments. See the [output checks](results/examples.csv) and [validation
summary](results/validation.csv).

| Version | Scope | Within 0.2% | Smallest uniform cap, % | Cap using worst observed pairs, % | Correct text |
|---|---|---:|---:|---:|---|
| W | all 18 | 15 | 0.944 | 0.944 | yes |
| W without B | all 18 | 18 | 0.026 | 0.028 | no |
| Together | all 18 | 15 | 0.813 | 0.813 | yes |
| Borrow | selected 6 | 3 | 0.814 | 0.814 | yes |
| Tail | selected 6 | 3 | 0.943 | 0.943 | yes |

The caps are rounded. Comparisons in [decisions](results/decisions.csv)
use exact ratios. On both medians and the least favorable pairings,
all three new versions still exceed 0.2% on inputs 184, 185 and 295.
The [individual counts](results/cells.csv) show why the best single
number can be misleading. With the two changes together, the excess
over the parent on an unchanged incremental Hello check dropped from
0.944% to 0.813%. With a print statement changed, the excess rose from
0.319% to 0.551%. At a 0.5% cap the number of violations doubled from
one to two as the maximum shrank. A smaller worst case can be a poor
reason to recommend a change.

## Reproduction

From `rollups/` the following command checks retained observations.
It verifies the arguments and aggregates the original subset profiles
again before using those results.

```sh
KSR_ROLLUP=162859 python -S src/reexport_results.py
```

A fresh experiment requires a matching source build on Linux. Follow
the [subset setup](../../powerset/README.md) for #162859, using the
same absolute paths. The command below requires identical binaries for
W and W without B to reuse the original measurements. If rebuilding
elsewhere, repeat the subset study and use its `builds` and
`observations` directories under `original`. Select its location
using `--initial "$original"` in both commands. Retain every version's records.

```sh
export KSR_ROLLUP=162859
export PYTHONPATH=src:case:abi:mechanism:factorial:replication:powerset:repair/reexports
out=$(mktemp -d)
python repair/reexports/evaluate.py "$lab" "$out" --cores 0 1 2
python -S src/reexport_results.py --measured "$out" --output "$out/results"
```

The public observations are the default initial reference in both programs.
The evaluator uses up to two CPUs for building. The profile workers
use one CPU each, with a lock per configuration. The selection of the
six controls uses the original W results and should not be updated to
match new outcomes.

The profile positions are keyed by configuration and version. The
`cells` table includes medians and extrema for the new and reference
versions, with changes in basis points. In `decisions`, `control`
means the six selected keys, `alerts` means all 14 flagged increases,
and `protected` includes four other changes that decreased on the
service. The latter use W as the budget reference. An exact tie with
the upper limit passes. A positive `both` requires all costs in scope
and all prescribed examples to pass.

## Where did the opposite shifts come from?

Follow-up design, 22 December UTC, after the measurements above and
before collecting function totals for these compilers. Only the total
counts for the three failed checks were retained. There are two
questions.

1. Is the deterioration on the patched Hello check carried by the
   resolver routines changed by Borrow? A direct copying explanation
   suggests that more work appears in the resolver on 184, less on
   185. We will total the labels containing `rustc_resolve` separately
   from the remaining named and unknown labels. Require the correct
   direction and at least half the net amount on each input for this
   explanation to account for the main contrast. Count the full group
   even if some of its functions move in opposite directions.
2. Do the largest increases and decreases point to the same operation?
   With the same input state and the same versions, rank individual
   labels by change in cost and record both extremes. These labels can
   include inlined operations and different generated bodies. They
   indicate where work was charged. They cannot prove a semantic cause.

Repeat all five versions on checks 184, 185 and 295. Use three new
Cachegrind runs per cell. Require the same binaries, input hashes,
working directory, arguments and warm-up procedure as for each earlier
measurement. Compare every version against W with no exclusions. Check
the total changes against the earlier measurements and report any sign
reversals. Use all labels from the run with median total cost so that
the sum of contributions agrees exactly with the net. Also report the
range over cross-run pairs. The primary contrast here is Together
versus W on the two Hello inputs. The other edits, deletion and the
third failed workload help interpret it. Leave the original performance
decisions above unchanged.

After the commands in the reproduction section, retain `lab` and
`out`. The following uses the preceding builds and package hashes.
If the initial study or reexport observations were collected elsewhere,
pass `--original` and `--edits` with their respective observation parent
directories to both programs.

```sh
traces=$(mktemp -d)
python repair/reexports/trace_checks.py "$lab" "$out" "$traces" --cpus 0 1 2
python -S src/reexport_trace.py --folder "$traces" --output "$out/results"
```

For offline use, `python -S src/reexport_trace.py` reads the compressed
records under `traces/`. The sum over every recorded label must equal both
the profile total and the independent log count. For each compiler and
key, ties in the median use the second position after stable sorting by
total. `trace_areas.csv` compares broad groups. `trace_ranks.csv` gives
the ten largest increases and ten largest decreases when available. A
zero in a difference can represent the absence of a label in both runs.
Each reported range holds the group membership or individual label fixed.

### Resolving costs with no function label

We examined the first two Together contrasts while these profiles
were completing. Both showed 9,098 fewer instructions charged to
resolver labels. The opposite movements in the totals were instead
present in the unresolved counts, including an increase of 80,486 on
184. Cachegrind's label `???` does not specify a file. Before
collecting further profiles we chose a second instrument. Callgrind
records the loaded object separately from the function name.

Use W, the deletion and Together on **all three** failed inputs, three
times each. Keep the same compiler bytes and commands, with a separate
warm-up for every incremental run. Count self instructions once by
loaded object. Drop the inclusive costs attached to calls. In addition,
report the subset with missing or address-only names for each object.
No search for a subset of hot functions. Which object contributes most
to the contrast between the two Hello states? Compute the change on
184 minus the change on 185 with W as reference for each. Use the
entire process with the median total each time and also report ranges
over all assignments of runs. An object can identify where to look,
without identifying the source operation, a code defect or its cause.

### A test of allocator sensitivity

22 December UTC. In the six Hello sets of profiles that have completed, the
opposite shifts are visible in libc. Counts with no function name in
libc increased by about 80,000 on 184 and decreased by about 20,000
on 185 after the joint edit. This is compatible with changes in work
for allocating and releasing memory. It would also be compatible with
other changes, such as moving bytes.

We will change one allocator setting without changing the tools or
libraries on disk. The guest uses glibc 2.41. The
[GNU C Library manual](https://sourceware.org/glibc/manual/latest/html_node/Memory-Allocation-Tunables.html)
explains the per-thread cache and setting `glibc.malloc.tcache_count`
to zero. The dynamic loader, run under Callgrind with collection off,
reported the requested settings of 0 and 7. No compiler measurements
using either explicit setting have been run.

* Repeat the joint edit and W at both values on the same three inputs,
  with three processes per setting. Set the tunable in the command
  environment for each warm-up and final compiler execution. Leave
  the Cargo preparation and the system unchanged. Give both conditions
  an environment string of the same length. Record the explicit
  setting and the loader check. Keep all object totals. Do not assume
  that the unset case and the explicit 7 setting give identical results.
* First look for the same direction on both Hello inputs with the
  explicit setting of 7. With the thread cache disabled, does the
  difference in the two libc contributions shrink by at least half
  in absolute value? This is a sensitivity check, not a performance
  target. Report the totals even if the change grows, reverses sign
  or the other contrasts fail. Use medians and all combinations of
  observed runs, including for the difference of differences.
* Neither a sign reversal nor a change of magnitude establishes which
  function inside libc is responsible. The tunable can affect many
  allocations in the same process. No original cap decision is revised.
  No change to user installations is proposed.

### Results on the three inputs

Every one of the twelve edit-by-input comparisons kept its original
direction across all pairs of fresh runs. The [45 Cachegrind
profiles](results/trace_areas.csv) corroborate the initial observation.
The resolver labels contributed exactly −9,098 instructions on each of
the two Hello checks. Together cost 68,016 more instructions than W
after the print edit and 32,769 fewer on the unchanged input. The gap
between those effects is 100,785 instructions. Of that gap, 100,373
were in labels without a function name.

In 27 new Callgrind runs, the process gap was 100,857. Of these,
100,681 were in the C library and 176 in the compiler driver. The
[object table](results/trace_files.csv) and [difference between input
states](results/trace_states.csv) are independent of the earlier
Cachegrind profiles. All summands for each tool come from the same
selected runs. The two tools give slightly different totals.

The last 36 Callgrind profiles use explicit settings. Each cell below
subtracts W from Together under the same setting. Brackets cover all
pairs of measured runs, without a distributional assumption.

| Incremental input | Cache limit 7 | Cache disabled |
|---|---:|---:|
| Hello, print edited | +67,984 [67,922 to 68,012] | −39,967 [−40,697 to −39,721] |
| Hello, unchanged | −32,719 [−32,889 to −32,688] | −11,693 [−11,810 to −11,034] |
| issue-88862 | −123,428 [−123,433 to −123,300] | −150,269 [−150,360 to −149,630] |

With the setting at seven, the first two effects kept their original
directions. For the C library alone, the gap between them was +100,563
[100,563 to 100,720] at seven and −27,990 [−29,359 to −27,739] at zero.
Even the largest absolute gap at zero was below half the smallest at
seven. The [three inputs](results/cache_files.csv), [two Hello
states](results/cache_states.csv) and [test of the
prediction](results/cache_sensitivity.csv) show a reversal on the
print edit in the entire process. The absolute instruction totals
of **both** compilers on **all three** tests were higher with the
cache disabled. This is evidence that the marginal effect of the
compiler patch depends on allocator policy. It is not a reason to
disable the cache, nor does it identify any one runtime routine.

Run the two additional stages with the retained lab and build
directory, in the same environment as the label analysis above.

```sh
objects=$(mktemp -d)
python repair/reexports/trace_checks.py "$lab" "$out" "$objects" --cpus 0 1 2 --by-object
python -S src/reexport_objects.py --folder "$objects" --output "$out/results"
allocator=$(mktemp -d)
python repair/reexports/trace_checks.py "$lab" "$out" "$allocator" --cpus 0 1 2 --allocator
python -S src/allocator_sensitivity.py --folder "$allocator" --output "$out/results"
```

To check the archived runs offline, omit the two measurement commands
and run the analysis scripts without arguments. Each rebuilds its
three CSV files from the compressed records.
