# Does the difference require the external linker?

21 December 2026 UTC. This is a follow-up diagnostic. We know the Linux
and Windows results on the [nine official compilers](README.md). We also
know the two hello workloads on the 24 edited source trees in
[#165760](../factorial/LINK.md). Keeping A increases instructions versus
removing it by more than 2.7% when building an executable, but by less
than 0.08% in absolute value on object output. Cachegrind already omits a
separate profile of the child linker. We want to locate the work more
precisely. No measurement with the intermediate mode has been made.

## Observable implication

In this version, asking rustc to produce the material for a future link
can require it to work out exported names and calling conventions.
[The initial patch](https://github.com/rust-lang/rust/pull/165458/files)
consults the calling convention even for non-Windows symbols.
[The compiler](https://github.com/rust-lang/rust/blob/6f1c7ee0ec0ea64802f4b7a184b63b7efb645b3b/compiler/rustc_interface/src/queries.rs#L119-L148)
can serialize the link inputs to an `.rlink` file and return before
calling the linking backend. This permits three observations on exactly
the same binary and program.

1. Emit just an object with `--emit=obj`.
2. Request linking but stop at the serialized inputs with
   `--emit=link -Zno-link`.
3. Request normal linking with `--emit=link`.

In the 2021-edition ABI suite, retain both the small executable and the
64-export shared library. Keep their options fixed, including the single
front-end thread and single codegen unit, the inputs and all nine versions.
Require a nonempty output of the requested type. Do not run the products.
Inspect the provider count for `fn_abi_of_instance_raw` on separate
self-profile runs, as before. Use three fresh Cachegrind processes per
combination in seeded shuffled order. Fix the reference pairs to those
from the ABI study. Report the median ratios, separated ranges and query
differences in **all** three modes. Show differences between the two
log contrasts for the stop and object modes. Do not compare absolute
costs across different output products as a measure of speedup.

We expect the extra queries on the initial isolated change and the
opposite shift on the revert to be present already with serialized link
inputs and reduced or absent when emitting an object. We expect the
replacement trial to avoid the increase. If the instruction contrast
appears only with normal linking, the earlier internal work alone
cannot explain the result. If the provider count does not change at
this boundary, it cannot distinguish these modes. Agreement can locate
a step but cannot give the cost of an individual query. The two
programs are selected mechanism probes with known outcomes for full
linking.
## Replay and incomplete files

Two setup attempts stopped on the base compiler. The first returned
a profile without all required measureme streams. A diagnostic edit
then broke collection of the first instruction result. Neither attempt
produced a complete record or entered the comparison. The reader checks
the header and all three streams. A successful compiler invocation can
still leave an unreadable self-profile. The reason for that intermittent
behavior is unknown. The runner retries only missing or malformed stream
frames, at most twice, recording each failure in `unreadable`. It accepts
the first readable profile regardless of the counts. Cost measurements
do not use this retry mechanism.

From `rollups/`, use the [same platform and setup](../REPRODUCE.md) as
for the other official CI binary checks. Pick an available logical CPU.
Only the run command fetches the pinned archives and invokes compilers.
The calculation reads the original ABI study for comparison.

```sh
export PYTHONPATH=src:case:abi
temp=$(mktemp -d)
taskset -c 4 python abi/output_probe.py "$temp/cache" "$temp/data"
python -S src/output_results.py --observed "$temp/data" --output "$temp/tables"
```

The calculation produces `output_counts.csv` (one row per compiler,
input and mode), `output_pairs.csv` (six fixed transitions) and
`output_differences.csv` (differences between log changes in natural
log percentage units). In the counts table `providers` is the number
for the specific ABI query. `events` counts all query provider events.
The cost and count of the earlier full-link run are included for
comparison. All raw instruction counts and provider counts remain
separate. The output names in the records refer to the temporary
products that the runner checks before discarding each compiler run.

## Findings

The [raw observations](output) cover nine compilers, two programs and
three outputs. All 162 instruction measurements completed. Four of the
54 separate self-profiles required one retry for an incomplete stream.
All 18 link provider counts agree with the earlier experiment. For a
given compiler and program, the largest absolute drift of a link median
against its previous measurement was 0.222%.

Here are changes in median instructions from each comparison's own
base. Parentheses give changes in provider executions from separate
traces. An integer in parentheses is a difference in executions, with
no unit of percentage.

|Comparison|Program|Object|Stop before linker|Link|
|---|---|---:|---:|---:|
|Isolated #165458|hello|+0.157% (0)|+2.557% (+14)|+2.480% (+14)|
|Isolated #165458|exports|−0.017% (0)|+1.589% (+15)|+1.624% (+15)|
|Revert #165856|hello|+0.008% (0)|−2.430% (−14)|−2.347% (−14)|
|Revert #165856|exports|−0.313% (0)|−1.500% (−15)|−1.512% (−15)|
|Trial of #165881|hello|+0.075% (0)|+0.090% (0)|+0.082% (0)|
|Trial of #165881|exports|+0.506% (0)|+0.307% (0)|+0.329% (0)|

The [complete table](../results/output_pairs.csv) includes the original
rollup, the later isolated change and the later rollup. On the two
programs the isolated change cost 2.37 and 1.59 log percentage points
more when stopping before the linker than when requesting an object.
[Extreme comparisons](../results/output_differences.csv) put the
differences between 2.33 and 2.40, and 1.39 and 1.71, respectively.
The sign reversed on both programs at the revert. The trial still cost
instructions even though the extra provider calls disappeared. The
stopped and object modes differ in several tasks, including preparation
and serialization of the link inputs. These measurements locate a
mechanism before the external linker. They cannot price an individual
query or identify all the work that changed.
