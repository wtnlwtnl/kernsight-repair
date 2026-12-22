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
## Two other places with similar total costs

22 December 2026 UTC, after obtaining the size results on #163111 and
the parent and rollup profiles on #166613. The first single addition
in the second case is still running. We have inspected byte-function
disassemblies, **not** those of the two functions below. This is a
post hoc test. The costs suggested the lengths to look for.

* #163111. The upper half of a 30 MiB binary file adds 9,830,400
  instructions to the recorded table-growth label on the parent and
  on #163108 alone, compared with 10,813,440 on the rollup. The text
  file shows the same pattern. Check for a loop of length 10, 10 and
  11 in the three executable images, respectively.
* #166613. Adding 30 MiB of ASCII costs about 19.66 million instructions
  on the parent versus 23.59 million on the rollup in
  `Interner::intern_str`. Check for a loop of length 10 and 12,
  respectively. The earlier table-growth label is absent here.
  An absent symbol is not evidence for absence of the operation.

Use the same direct backward-branch test as above. Look for the named
symbol without inspecting the lengths as a selection rule. Retain
every candidate regardless of length and mark no prediction if the
symbol or qualifying loop is ambiguous. For the table use the upper
half of either file over all three sizes of the other. For the
string function use the complete range of ASCII file sizes available
in the four-corner test. Report errors even close to zero. The loop
counts concern the measured binaries. We have no prediction here for
which source edit affected register allocation, the effect of repeated
non-ASCII characters, or transfer to other compiler builds.
The first name lookup, before inspecting instructions, shows that
demangling hides a `.cold` suffix for both names on the earlier parent.
In the complete static symbol table keep both the original routine
and any such compiler-split fragments. Group by exact mangled name
after removing only a terminal `.cold`. Retain the flags and body
inventory by fragment. Require one routine, one unsuffixed entry
and one qualifying loop across **all** these fragments combined.
If the test fails, report the counts with no unique prediction.
## Resolve the ambiguity with a separate observation

22 December 2026 UTC. The static rule alone failed in **all five**
additional checks. The earlier table-growth function contained five
eligible loops and the later string label identified more than one
routine. Choosing the loops whose lengths agree with the observed
cost would beg the question. Keep the failures in the static table.

Use Callgrind's instruction positions on the same five Linux CI
compilers. So far only a small unrelated C program has been used to
check the trace format. Do not use the observed execution counts to
change which candidate loops are included. Record every static
candidate in each of the two labels and the original byte routine
on #163111, including candidates whose instructions did not run.

On #163111 change 15 to 30 MiB separately on each axis with the
other input empty, using the parent, #163108 and the rollup. On
#166613 use zero and 30 MiB of text with the binary empty, using
the parent and the rollup. One trace per compiler and setting, 16
traces total. These are targeted checks of execution counts,
not additional replicates of the original cost study.

For each compiler, label and size contrast, ask which candidates
have **every** instruction execute exactly once more per added
16 bytes. Also retain the smallest and largest changes per candidate.
If exactly one loop qualifies, report its length against the prior
forecast. Otherwise leave the length undetermined. An input with
a different short path at size zero might violate exact equality.
As a secondary description, report the distance from equality,
without allowing a different tolerance to rescue an exact check.
Report a separate result for the original byte routine when changing
only the text file. That control should add no iterations to its loop.

The object, digest, compiler command, data sizes and shared inputs
must agree with the earlier run. Count only instruction execution,
excluding callee costs, summing multiple records per instruction.
Keep identifiers relative to each named function. The raw dumps
contain paths and processes and are temporary. These traces can
identify which assembly was executed. They cannot demonstrate why a
compiler selected one sequence, prove that two builds will always
differ or identify a change a developer should roll back.
### Two supplementary traces with a nonempty starting point

After the twelve #163111 position traces and before collecting **any**
position trace on #166613, we fixed one additional comparison.
The earlier upper-half interval avoided a potential short path for
empty inputs. The later experiment has a zero-length starting point
and its Cachegrind function totals do have small remainders. Keep that
primary comparison, then measure 15 MiB of ASCII on the later parent
and rollup with an empty binary file. Compare to the same 30 MiB runs.
We predict that all instructions in a unique loop will each gain
983,040 executions, with lengths 10 and 12. The 15 MiB setting has
not been profiled on these versions. This adds two traces, giving
18 in total. The two comparisons share endpoints and are dependent.
