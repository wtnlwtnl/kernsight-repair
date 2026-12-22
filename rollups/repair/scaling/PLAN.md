# Does sharing a compiler scan save work in a later revision?

22 December 2026 UTC. Exploratory extension planned after observing the
five-probe results for Fuse and for the scan on W. No performance data
on the versions or generated dependencies below have been collected.
We chose a mechanism test where the amount of work can be changed
without changing the source text of the program being compiled.

## Version and intervention

Use Rust [bd0fb33](https://github.com/rust-lang/rust/tree/bd0fb336e8ff18611c2743d68fd5ae792664e3d8),
the final merge among the [rollups of 21 December](../../context/reader_live/day.json).
The service showed no instruction increase for this rollup. We did not
choose a case of repeated performance trouble. We already verified the
two calls in [base.rs](https://github.com/rust-lang/rust/blob/bd0fb336e8ff18611c2743d68fd5ae792664e3d8/compiler/rustc_codegen_ssa/src/base.rs#L1018-L1024),
the two traversals in [linker.rs](https://github.com/rust-lang/rust/blob/bd0fb336e8ff18611c2743d68fd5ae792664e3d8/compiler/rustc_codegen_ssa/src/back/linker.rs#L1715-L1798)
and successful application of [the original patch](../fusion/fuse.patch).
This check says nothing yet about compilation or performance.

Build that revision unchanged and again with **only the shared scan**.
Do not transplant the other parts of Joint. Make an additional untimed
build with both implementations to verify ordered lists, visit counts
and name reuse as for [the original compiler](../fusion/README.md).
Keep one snapshot per version. Build all dependencies with the
unmodified compiler. Check whether the same target library file hashes
can be used throughout. Use one workspace path for each comparison.
The test concerns a later revision of the same project on the same
machine. Do not pool these cases with the 31 or 58 service tasks or
treat a later version as an independent project.

## Varying the work

Compile a fixed binary against one precompiled Rust dependency.
Keep a single entry point used by the binary. The dependency also
defines 0, 16, 128, 1,024 or 4,096 additional public functions with a
fixed type and simple arithmetical bodies. At every nonzero size build
two variants with the same functions. In one, each has an explicit
unmangled C name. In the other the symbol receives its ordinary Rust
name. We expect the first group to pass the export threshold for
executables. Check this prediction against the instrumented build,
including any extra compiler-generated entries. Use a single common
zero-size reference. Check resulting executable behavior. Also run
the same consumer requesting only an object file.

Measure only the final compiler command. No instrumentation of the
preliminary dependency build, execution of the application, or child
linker. Use the same Cachegrind configuration, a single compiler thread,
no incremental compilation, debuginfo 2, one code generation unit,
LTO disabled and three fresh processes per setting and version.
Alternate the first compiler. Keep object results even if the
collector is never reached. Report process failures and missing results.

## Contrasts

Let S be baseline minus patched instructions. Report raw medians and
the range over all pairs. The two main questions are whether S on the
executable rises between zero and 4,096 named exports, and whether it
is greater there than with 4,096 ordinary names. Show the intermediate
sizes, corresponding object contrasts and exact worst pairs as well.
Take the same difference of the two S values for object output as a
control for differences outside link preparation. An increase in S with
ordinary names can reflect saving visits even without sharing names.
Run commands with no injected changes in version identifiers.

This test can link the effect to opportunities for reuse. It evaluates
controlled symbol lists. It cannot say how often a real dependency has
such a list, what happens with a different linker or how much elapsed
time users would save.
