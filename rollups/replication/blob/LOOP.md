# Which operation changes with each 16-byte block?

22 December 2026 UTC. This is a post hoc mechanism check. In the size
experiment on #163111 we have seen the first two member traces and part
of W. For the binary-only input, the recorded count under
`ByteSymbol::intern` increases by 9,830,400 instructions from 15 to
30 MiB on #163107 and W, and by 11,796,480 on #163108. The difference
is exactly two instructions per 16 bytes. A disassembly of that function
on W contains a straight-line loop with ten instructions whose byte
offset advances by 16. At this point we have not inspected the loop on
any other compiler or inspected the size results on #166613.

## Test

1. Inspect the `ByteSymbol::intern` function of the five CI compilers
   on #163111, all six CI compilers on #166613 and the two corresponding
   local source builds used in the [transfer check](MERGE.md). Verify
   each CI compiler archive or the local driver against the original
   digests. Inspect *all* identifiable simple loops in this function.
   Record missing symbols and ambiguous cases. We are interested in the
   compiler's code generation for a slice traversal, with no source change
   to the benchmark between compiler versions.
2. If there is exactly one unconditional-body loop advancing the offset by
   16 bytes, predict an increase of one execution of each loop instruction
   for every extra 16 bytes of input. Count the conditional back edge as
   an instruction. For #163111 compare 15 and 30 MiB, holding the ASCII
   input length fixed. For #166613 use 0 and 30 MiB and report the residual
   from predicting the entire slope down to empty input. The empty input
   may take a short path. Use the per-function counts from the size studies,
   every repetition and all available ASCII input lengths. Do not demand
   that the prediction also account for changes in other functions.
3. An exact slope match helps identify what was executed. It does not
   identify a source-level cause of an optimizer or register-allocation
   decision. It also does not imply that the change was intentional, that
   the compiler is incorrect or that changing this source is a safe fix.
