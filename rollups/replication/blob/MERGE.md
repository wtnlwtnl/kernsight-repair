# Does a second size-sensitive alert require a change in isolation?

22 December 2026 UTC. Development follow-up. The [size experiment on
#163111](PLAN.md) is running. When recording this plan we have not inspected
any size or attribution results. We know the four full-size observations
for [#166613](../bridge/PLAN.md), including all single additions on the
published CI binaries and the local source builds. We have not measured
truncated inputs on any of them.

For key 243, on the published CI compilers the entire rollup W costs
3,927,229 more instructions than the parent P. Each member alone differs
from P by fewer than 24,000 instructions. The source builds of W and P
differ only slightly. Thus even without a matching member there may be
an increment close to the 30 MiB / 8 units motivating the earlier test.

Repeat the size test on this key. Use all six CI packages (P, W and four
single additions from the bridge study). Include the unmodified local
source builds for P and W. Do not rebuild them. Keep the bridge harness
and matched compiler commands. Test the four corners of the 0 and 30 MiB
grid plus the two-byte replacement of the 30 MiB ASCII file when both
files are present. Run each setting three times per compiler. Compare
only within each build method.

Evaluate the four predictions from the original plan for the change
in the W minus P contrast relative to empty inputs. Report the same
quantity for each isolated addition. We expect at least one size model
to improve over a fixed increment on W in the CI packages. We expect
any dependency to be much smaller on the isolated additions and on the
source pair. Show residuals, including the cases where these expectations
fail. Use the largest absolute residual across all four corners.
Treat the replacement-text case separately. Compare leading functions
if symbols resolve. The two rollups are from the same project. The
inputs were selected after seeing the full-size counts. This is an
explanation check, with no estimate of frequency or out-of-sample accuracy.
