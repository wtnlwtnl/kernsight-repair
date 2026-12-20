# Does re-preparing a batch help when a site owns many queries?

The original [two-site experiment](whole-suite.md) completed without
a single complete return. Eleven of its 16 primary changes had a
supported fixed alternative in the independent assessment table.
Across cells, only one anchor was retained. We have seen these
results, the order imbalance on the [individual query jobs](engine-change.md),
and progress and elapsed time of [the randomized test on triples](engine-order.md).
We have not inspected its decisions or numerical outcomes. We record
this design before any new execution. A negative result is retained.

Use the fixed prefixes from all 80 suite deployments. Restrict new
measurement to the 37 timely changes and two timely shams (check
counts against the archived traces before execution). The four
unchanged cohorts are controls. No early or missed trial can return.
Reuse the exact same workload sizes, releases, decisions available
(two sites), rankings computed from the two high readings and the
existing warm references. Use seed 68615977 and disjoint tickets.
Shuffle cases. Use a single worker at a time for each release, one CPU
and the same independent oracle and four boundary queries on all
bindings as before.

## Matched periods

Draw 19 new inputs per active deployment. For **all four bindings**
on every input, use a new random binding order shared by the following
two decision periods. Randomize which period is first by deployment.

* Shared prepares the immutable 15-query input once, including the
  independent oracle and expressions. It evaluates each binding and
  tests the answers outside timed collection as before.
* Separate prepares everything anew at the identical seed for each
  binding. Every binding is first after preparation. The total work
  in timed collections stays fixed. Preparation and IPC costs can rise.

The three pilot requests and 16 confirmation requests stay separate.
Test each decision on a new independently ordered 64-input assessment
under **separate** preparation. Each binding and input of that panel
is used for both decisions. There is only one assessment period here.
This reflects a single invocation after preparation, as in the reference
monitor. The unit is a deployment, with repeated deployments sharing
code and differing in input streams. Record per-query durations and
validity, the binding sequence, the boundary probes and wall costs of
both decision periods and the assessment. No retries for negative
decisions. Episodes may be resumed under the same environment and seed
from complete case journals after interruptions.

## Outcomes

Count complete decisions supported over all 32,768 assignments at the
original thresholds. The primary contrast is the number under separate
decisions minus that under shared decisions across the **64 changes**,
including zeros on absent and early trials. This checks transfer of
the intervention across edit granularity after the observations above.
Apply the exact two-sided sign test under the sharp no-assignment-effect
null including carryover, conditional on all other randomization, at
0.05. This is a follow-up study, sharing the query definitions of the
triple experiment. It does not constitute independent project evidence.

Report discordances in both directions, controls, anchor outcomes,
proposal counts, output discrepancies, held availability, five-point
claims, order and cost. Describe all six mapping baselines as before
with 12/16 and 33/64 and check every assignment by integer comparisons.
Preserve all original outcomes. Do not switch between return policies
on seeing the results, or reinterpret the two methods as a combined
test. An effect is for the preparation and checking protocol as a
whole. It does not identify any individual cache or hardware cause.
