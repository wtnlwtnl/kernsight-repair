# Which restorations are needed to meet the target?

This addition to the [mixed-release plan](mixed.md) precedes the first timing
of that study. Earlier single-worker, factorial and package measurements
informed it. It does not replace any of the planned comparisons. The intended
users can rebind at most two suspected changes and want to keep as much of
the new deployment as possible. The study treats a rollback as a potentially
costly **intervention**, even if it helps.

A measured benefit, a return to a target, and the need for each restored
member are different claims. A reduction of 36% from undoing two changes can
coexist with a reduction of 28% from undoing one. Both changes might help.
If 20% is sufficient and no local constraint is violated, the second rollback
can be avoided. Conversely two marginally small changes can suffice together.
These figures illustrate the decision only.

## Target and decision

Fix the eligible alarm, request generator, worker counts, reference limits,
order of the top two slots A, B and correctness oracle **before** observing
trial arms. In each block replay the same fresh request in independent copies
under 0 (installed), A, B, and AB, in uniform random order. In the benchmark
this is the restriction of the eight-arm random order to the four relevant
arms. A nonempty arm succeeds on time when

* its latency is strictly less than 80% of the latency of 0, and
* every worker is within 1.5 times its own load-adjusted warm median.

The second condition implies the job-level absolute bound. We explicitly
require the job-level bound too when local targets are disabled. Returning
a different checked output vetoes an arm on the entire batch. A timing miss
by a smaller arm can support the larger arm only on a block with matching
outputs for the smaller arm. An incompatible smaller solution is unknown.
The empty arm cannot improve itself. Under the primary **joint** rule a
block supports S if S is correct and timely and every nonempty strict
subset is correct but misses the timing target on that same request.
For a singleton there are no such smaller arms. The paired definition
requires neither additive worker times across versions nor monotonic
improvement as more code is restored.

A screen admits an arm on at least 9 of 10 supporting blocks, with no output
loss for that arm. Choose A, B, AB in that order among admitted arms. If none
qualifies abstain. Audit the chosen arm once on ten fresh blocks, using the
same rule on the chosen arm and its subsets. A failed audit undoes the action.
There is no attempt to salvage the release using the next choice. The first
screen needs 40 executions. The audit needs 20 or 40. Report the full counts
and separately simulate an exact cost reduction by pruning. If an arm cannot
reach nine even with every remaining request, or has lost output, remove it
from contention. Never remove a comparison still required by a surviving
claim. Never accept early. Confirm that pruning changes no decisions on
the saved observations. Measuring fewer arms can itself change timing.

## Scope of inference

Condition on the pre-screen history. For each candidate with conditional
probability of support at most one half on each fresh block, given every
previous block, the probability of reaching nine is at most
(10 + 1) / 1024. This follows by coupling successive binary observations to
independent uniforms, or by conditioning backwards on the count still needed.
The output veto can only decrease it. Taking the union across the three
predeclared candidates gives at most 33 / 1024 per eligible alarm **for this
policy**. Dependence among arms in one randomized block is allowed. Requiring
confirmation does not increase the bound. No squared error rate is claimed.

Under identically distributed independent blocks with fixed order randomization,
support probability above one half implies majority feasibility of S and
strictly less than half feasibility for each proper subset, by disjointness.
The converse need not hold. Report a separate intersection-union rule using
nine successes for S and nine valid misses separately for each subset. It
addresses the latter marginal objective. For a false candidate at least one
necessary comparison is null. The same tail bound applies to that comparison
and thus to accepting the conjunction. This interpretation concerns the
declared population of requests and noise, not an unconditional guarantee on
a particular release. Serial drift, selection across many alarms, reusing
requests and test-driven policy search break such extrapolations. An accepted
scope is inclusion-minimal within these choices. The procedure does not
establish which commit caused the regression, nor rule out a different
singleton outside the shortlist.

## Comparisons before observing timings

Run both monitors in the original plan. Use the first ten matched blocks for
the simultaneous screen, skip the second batch and use the original third
batch for its audit. Use the same ten and ten requests for these policies.
All use identical output vetoes and the same A, B, AB priority unless specified.
Recheck the original nine policies on their own schedules as planned.

| Policy | Additional detail |
|---|---|
| Joint | Primary rule above |
| Separate | Separate counts for target and for each valid miss |
| Smallest passing | Nine contract successes, without evidence against any smaller choice |
| Total | Nine total successes, ignoring individual health limits |
| Median | Median paired gain above 20% and each median time within its limit |
| Marginal | Contract successes plus nine paired local gains above 20% relative to 0 per restored member |
| Deletion | Same with each local comparator given by removing that member from S |
| Reduce | Require AB to pass the nine-success contract first, then remove a member when its singleton passes. Inspect A first. Audit chosen feasibility only |

Reduce is a direct two-element reduction heuristic. No baseline is labelled
as a published implementation of delta debugging. The primary comparison
is Joint against Smallest passing. Report ties and the effect on coverage,
including cases where stronger evidence rejects correct actions. No advantage
on this particular sample is assumed. Compare equivalent maximum budgets.
Count the minimum arms these rules would need after sharing evidence within a
block. For the pair-first rule include both singletons in the full screen.
When the chosen mask is a singleton, its audit uses only that arm and 0.
For AB the audit requires four arms for Joint, Separate and Deletion, and
two otherwise. The original benchmark spends more to enable counterfactuals.

## Untouched assessment

Use all 20 final blocks, disjoint from decisions, with the originally fixed
targets. Count an arm as feasible if it preserves all checked outputs and
satisfies the timing contract on a strict majority of blocks. A **minimal
success** requires a retained feasible arm and no feasible nonempty strict
subset. For comparisons requiring a failed subset, also identify cases with
any invalid subset output. Mark these separately as uncertain. Count feasible
overreach, invalid or late retentions, abstentions, rollbacks and missed
opportunities. Report separately the number of retained arms with a strict
majority of joint witnesses. Report the number that match known reversal
identity and the prior independent median endpoint as distinct outcomes.
The estimates from 20 blocks are empirical references subject to noise.

For each detector distinguish missed alarms, missed shortlists, absent
opportunities, screen rejection and audit rejection. The reference search
uses all three singletons and all three pairs in the assessment. No such
extra arm affects a decision. Quantify disagreement between deciding solely
from individual improvements and deciding against a target. Summarize the
336 primary releases, controls and three-reversal stress cases separately,
including single and double reversals, plus removal of each of the eight
changes in turn. Do not treat repeated changes as independent projects.
Explore 10%, 20% and 30% gain with fixed health and unchanged rankings, and
a job-level-only contract at 20%. All alternatives keep the primary monitor,
margin and sample count unchanged in the headline comparison. For an
independent execution of the joint method, use a separately fixed experiment
with a physical dispatch switch and disjoint assessment requests.

## Library interface

Use `kernsight.restore.restore` with `kernsight.jobs.Job` for two or more
private, side-effect-free callables. The default tests only the first alarm
of the combined monitor. Freeze the previous and observed callable tuples
and pass the exact observed object that served the last request. Work counts
are held at the alarm values. The input factory accepts a token and an audit
flag. It must return independent, equal inputs under the same token. The
default executor runs each callable separately at the specified count.
Pass a custom executor for dependent stages that returns stage durations in
positive integer nanoseconds and the complete logical result. The comparator
takes the installed and candidate results and must return a Python Boolean.

A final preservation callback can veto a tentative binding. Only literal
True passes. Without this callback the verdict covers only the compared
requests and timings. Any exception in the audit causes a rollback and
propagates. Switches are local to the private job, unsynchronized and not
intended for concurrent routing. The library can exploit a known identity
binding to check a single candidate. It abstains if the shortlist contains
no changed slot. The mixed study has no identity bindings. Histories in
the returned decision preserve each used request, checked output flag, arm
order and timing. `prune=False` retains the full scheduled evidence.
