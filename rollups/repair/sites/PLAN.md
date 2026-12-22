# Can we retain the field-read notes without a set per field?

22 December 2026 UTC. This is a development study prompted by six
failures of [Fuse](../fusion/README.md). We know the outcomes of
the source changes in #165760, the subsequent service data and the
implementation in #166264. We have seen several tool/library exchanges.
We are building the 16 subsets of #166613 and have partial observations
on its `include-blob` inputs. We have not measured the two earlier
field-related inputs on these compilers, tried the new representation
or instrumented either compiler for this question.

## A different part of the cost

In #165760 there were eight additions missed by A under our local
budget. For three, the whole rollup W was already within 0.2% of the
parent. The five violations were all B matches. Removing B helped on
all five, at the expense of field-read diagnostics. The forward edits
met the bound on three `unused-warnings` keys and missed on two
`issue-58319` keys. Four other configurations of the latter also missed.

In the second benchmark a long tuple struct derives `Clone`. Such a
derive carries Rust's marker for a trivial field read. One generated
method can account for hundreds of fields. A different representation
of the visited state (our Split and the earlier upstream #166264) may
help the traversal. It does not address the repeated allocation of
per-field sets and ordered copies. We expect many one-site entries
per snapshot on this workload. Test that prediction independently
from the instruction count.

The proposed change is a standard inline-storage optimization applied
to two specific structures. No priority claim for the data structures
or for tracking these sites. Do not alter the test programs, the
four-change lattice or its interpretation on the basis of these runs.

## On the later whole merge #166613

Keep the actual upstream scan from #166264. Freeze a factorial of
the following two edits, also measuring each alone.

* **Collect** stores a single distinct usage site in the map value.
  On seeing a second, different site, promote to the original hash set.
  Repeated use by one site must not cause promotion. An ordinary live
  use must still clear all the sites of that field.
* **Store** uses the existing SmallVec with one inline entry for
  the ordered snapshot. Multiple sites must retain the stable sort by
  definition path. The public query should see the same sequence.
* **Inline** uses both. It is the proposed edit, regardless of how
  the separate variants perform.

Use the existing whole-merge build and the [13 keys](../indexed/PLAN.md)
already selected for the representation comparison. Reuse each set
of three observed baseline counts. For every variant record three new
processes per key. Compare each to the unedited whole on that key,
including the original four `include-blob` controls. Report the
difference in instructions and whether the saving reaches 0.2% of the
unedited cost on medians and every pair of observed repeats. Show the
two individual edits and the departure of their combined saving from
the sum, with each compiler used once per contrast. The primary test
is whether Inline saves at least 0.2% on **all six** `issue-58319`
tasks on medians. Report increases separately.

For a mechanism check use a separate, untimed build instrumented
at snapshot creation. Compare ordered lists to a reference check
and count single and multiple sites on these workloads. Separate
an empty snapshot from no execution. Include synthetic controls
using wide tuples with no derive, Clone and Clone with Debug, and
a repeated-use case. Check the same diagnostic witness and all
244 previously selected files at the same revision on the three
timed variants against W. No equivalence claim follows from passing.

## Back on the earlier merge #165760

Test the same two edits together on top of Fuse, even if the
primary test above fails. Generate a patch against Fuse, verify the
source, rebuild Fuse as a control and report any mismatch in the
compiler, driver, documentation tool or target files. Keep the
development status of these inputs explicit. Repeat the 58 measured
service configurations, five development probes and the two object
variants. Verify diagnostics and test statuses. Report changes from
Fuse, the number under the 0.2% cap relative to the original parent
and any new failures. The critical keys are the six `issue-58319`
violations. Treat faster or slower unaffected inputs as evidence
against a simple attribution to saved allocation. No search for a
more favorable tolerance. A build or diagnostic failure is an outcome.
