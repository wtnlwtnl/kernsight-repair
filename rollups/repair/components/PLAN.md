# Does the reduction follow the compiler or its target libraries?

22 December 2026 UTC. Exploratory comparison within #165760. We know
the outcomes for the four [individual removals](../removals/PLAN.md)
and most of the combined removal, and the diagnostic Fuse results.
We have inspected the installed files. We have not tried combining
parts of any of these local builds. A [separate attempt](../../replication/tests_only/)
using official CI binaries built at different Rust revisions failed
the compiler's library compatibility check.

## Reason

The installation digest covers all files, including the compiler
driver and tools. For two removals, A and D, only the driver differs
from W. Removing B or C also changed rustdoc and all 53 files under
`lib/rustlib`. Those files are produced when rebuilding the target
library with a changed compiler. A decrease observed after a complete
rebuild could depend on which files a compiler has to read.

## Planned checks

1. Recover file inventories for W and all single removals from the
   frozen packages. Match their complete digests to the measurement
   records. Also check the combined choice, replacement, Both, Joint,
   comparison against the original parent and the new Fuse edit.
   Only the latter edit's diagnostic panel is available so far.
2. For each of B and C, swap the entire `lib/rustlib` subtree in both
   directions between W and the removal. Leave both tools and the
   driver together. Keep file paths and library names. Do not patch
   compiler fingerprints or bypass Rust's compatibility checks.
   Check compilation and documentation with the standard library.
   Report tool failure explicitly and do not use that pair if rejected.
3. Include **every single-removal match** to those two members in the
   original 31 tasks. This gives nine keys for B (including four also
   matched to A) and one for C. Reuse the original observations on W
   and the corresponding removal. Request three fresh Cachegrind
   runs for each new combination with the very same command, tasks,
   working directory and measurement procedure. No replacements.
4. Use W as a common scale. Report the instruction reduction due to
   switching tools at each fixed library and due to switching libraries
   at each fixed tool. A reduction of at least 0.2% of W counts as
   substantial here. Report agreement using medians and using all
   observed pairs, with the same W for the denominator when it enters
   the difference. Show whether differences can reverse, including the
   documentation key where removing C alone did not clear that bar.

An accepted hybrid can clarify which installation component carries
an effect under these settings. It is not a supported Rust toolchain,
a substitute for a maintained fix or an estimate for unknown workloads.
