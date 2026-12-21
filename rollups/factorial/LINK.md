# Separate output-mode comparison

Added after the first A-111 run and a partial Z-111 run in the
[source experiment](PLAN.md), on 21 December 2026 UTC. The optimized
hello object-only contrast looked much smaller than the contrast in the
archived binary compilers. The latter produce an executable. Avoid
confounding this difference in output with the stage of the compiler.

Keep the original finite decisions and inputs intact. In a separate run,
repeat the two hello inputs with the same options except for changing
`--emit=obj` to `--emit=link`. Use the fixed suite source in both modes,
three fresh processes per variant and optimization, and Cachegrind as
before. Count rustc's own work while preparing the link. The external
linker is not separately profiled. Never execute the generated program.

Attempt measurements on all 29 distinct source states using the same
compiled binaries. For the original state, use the planned repeat at the
end of the 24 combinations. The first copy has already been released from
the staging area. Require the hashes of the paired compilers to agree with
their per-state records. Preserve the separate repetition to assess drift.
Report any failures. Show how mode affects the observed consequences
of keeping, removing and replacing A. Any finite menu result substituting
the two link measures is an exploratory sensitivity check.
