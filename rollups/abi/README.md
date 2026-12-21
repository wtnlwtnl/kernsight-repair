# What did reverting #165458 give up?

[Plan and selection](PLAN.md) · [Flags at the actual reversion](../results/action_groups.csv) · [CPU contrasts](../results/abi_cpu.csv) · [Query counts](../results/abi_queries.csv) · [First harness](../results/abi_checks.csv) · [Common harness](../results/abi_compatible.csv)

The upstream [revert](https://github.com/rust-lang/rust/pull/165856) landed
on the main line. The [trial](https://github.com/rust-lang/rust/pull/165881#issuecomment-6836479873)
is based on that revision. The eventual replacement was a different commit
in [#166059](https://github.com/rust-lang/rust/pull/166059).
These are local checks on archived Rust CI compiler binaries. The
[separate source exercise](../factorial/PLAN.md) changes the bundle directly.

| Pair | Median change on hello | 64 exports | itoa | MSVC suffixes before → after |
|---|---:|---:|---:|---:|
| Parent → #165458 | +2.448% | +1.473% | +0.003% | 0 → 3 |
| Parent → #165760 | +2.624% | +1.684% | +0.037% | 0 → 3 |
| Parent of revert → #165856 | −2.350% | −1.632% | −0.036% | 3 → 0 |
| Revert → trial | +0.092% | +0.364% | −0.0001% | 0 → 3 |
| Later parent → isolated #165881 | −0.075% | +0.015% | −0.017% | 0 → 3 |
| Later parent → #166059 | +0.012% | +0.145% | −0.009% | 0 → 3 |

## Measurement

* Three fresh Cachegrind processes per input per compiler, with types
  interleaved in seeded order, yield 81 user-mode instruction counts.
  The ratios compare medians to each transition's own start. The CSV also
  compares the extrema of the three runs. Counts include rustc's own
  code generation. They do not time the emitted binary or measure a whole
  CI build. The profiles use one compiler front-end thread, one codegen
  unit and optimization level 3. See [the commands](rerun_abi.py).
* A separate process per compiler and input records query-provider events.
  The [reader](queries.py) accepts a restricted subset of measureme v9.
  It counts executions by name. In the hello build, executions of
  `fn_abi_of_instance_raw` rose from 12 to 26 on the original change,
  fell from 26 to 12 at the reversion, and remained at 12 on the replacement.
  The corresponding numbers for the exports input were 64 and 79.
  Counts alone do not identify the source of every instruction.
* Cross-compile the fixed tests from [#166059](fixtures.json) on Linux for
  two i686 Windows targets. No Windows executable was linked and run.
  Inspect assembly labels, six LLVM IR definitions, six COFF symbol
  spellings and three symbols in the MSVC ThinLTO archive. These checks cover
  a small portion of the upstream suite.

## Protocol changes and negative checks

The first prelude from #166059 uses language features including the
`k#pattern_type` syntax that older compilers do not accept. The unavailable
checks for the parent, #165458 and #165760 are explicit in [observations](observations/).
The second run uses an identical [small prelude](portable.rs) across **all
nine** compilers. [The runner](recheck.py) verifies that only the prelude
is changed and checks the compiler hashes. [Results](compatible/) agree
on all comparable counts and missing names with the first run.

The initial parser counted only the 49 common assembly expectations.
We added a separate check for three target-prefixed expectations after
inspecting the labels saved during the first exercise. For the over-aligned
two-word argument, MSVC-targeted fastcall, stdcall and vectorcall names
ended in 4 (the expected suffix was 8) before the change and after reversion.
The GNU target always encoded 8. All 49 common expectations passed in
every supported run. Both targets matched two of six LLVM IR names on the
unfixed versions and all six on the fixed versions. The six COFF checks
on a different set of functions and all three ThinLTO checks always passed.
A successful object-level check did not establish agreement at earlier
stages of code generation.

Recompute both tables without any compiler using
`python src/local.py --part abi` in the rollups directory.
