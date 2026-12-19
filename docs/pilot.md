# How much evidence should be spent before selecting a restoration?

This protocol adds one allocation experiment before any timing of the
[mixed releases](mixed.md) or [two-stage applications](pipelines.md).
We have seen the previous 480 releases, reverse histories, and part of the
three-case history study. They inform this design. Keep all earlier policies.
The experiment tests a change of procedure, not a new null hypothesis.

## Rationale and budget

The [joint rule](minimal.md) spends 40 executions on screening and up to
40 on confirmation. It requires nine of ten witnesses twice. For independent
blocks with support probability 0.8 for a single viable action, valid outputs,
and no competing proposals, this succeeds with probability 0.1412. This
protects the initial choice as well as the action that survives. In a test
replica a failed proposal can be discarded without any production switch.
Only the final decision then needs inferential protection. Can we spend the
first 40 executions more usefully?

Freeze a ranking of reversible changes at the alarm. Use a downward-closed
family (if AB is in it, A and B are too). In the primary experiment use
every singleton and pair among three changes. Probe them and the control
on **three** distinct fresh requests. Retain candidates that have no output
failure and at least two joint witnesses. Nominate one in increasing order
of cardinality, then lexicographic order of its positions in the frozen
ranking. The pilot may make mistakes. Never expose its result to traffic.

For just the nominated set S, collect **13** new requests. On every request
measure all subsets of S, including the current deployment and S. Require
ten joint witnesses and valid output for S on all 13 requests. Never swap
candidates after seeing one confirmation. Stop for futility on the fourth
non-witness or an invalid output of S. Also give the unpruned cost.
If a separate behavioral guard is available, a failure still vetoes the
change. This method makes no claim of safety suitable for an irreversible
switch or a production experiment. A pilot diagnosis is a hypothesis.

Three is the smallest odd pilot that tolerates one non-supporting request.
With at most 80 executions, 7 pilot arms cost 21. The worst-case confirmation
has four arms and fits 14 blocks. Among fixed nonrandomized binomial cutoffs
with size at most 0.05 and at most 14 blocks, 10 of 13 has the greatest
power at 0.8. We chose 0.8 as a design point, not an estimate. The complete
policy spends at most 73 executions. A singleton costs 47 and abstention 21.
With two changes only, the respective maxima are 64, 38 and 12. For a
single qualifying action at support probability 0.8 and the same simplifying
assumptions, the pilot and confirmation pass with probability about 0.67.

## What the confirmation guarantees

Condition on the full selection history including any adaptive pilot and
ranking. Let each next block of a chosen null action, conditional on the
history so far, have probability at most one half of being a witness. Then
the probability of a wrong final claim for that action is bounded by

    (1 + 13 + 78 + 286) / 8192 = 378 / 8192 = 0.046142578125.

The bound follows by backwards induction on the remaining blocks using
the fact that the pass probability increases with one more success. Integrate
over the history, counting no-selection as no error. No correction for the
number of pilot candidates is necessary since precisely one may be confirmed.
This is a **per-trigger** conditional bound on a null of low joint support.
It is weaker numerically than the original 33/1024 bound. It is not a
guarantee on speed in production, the deployed error fraction, repeated
alerts, future behavior, or the truth of an injected reversal label.
Arbitrary time dependence, cache warming and changes of request mix can
invalidate the premise. Deterministic support from repeated identical
requests is not external validation.

## Comparisons with identical observations

Use the combined detector and the projection order. Do not consult the
release labels to propose a set. An early alarm or no alarm keeps no set.
The mixed-release primary outcome is held-out inclusion-minimal attainment
under the per-worker contract on the 336 single and double reversals.
Report mistakes, abstentions, mean executions, pairing and sensitivity to
omitting all triples containing one routine. Forwards, counted and hidden
load, and the out-of-budget triples stay separate. Also show a full-job
contract for mixed releases. For the interacting pipelines use the total
contract and the held-out behavior check. The reference is the 20 unused
blocks of each experiment. Keep the original function-switching study
separate from this counterfactual replay.

Use the first three blocks of batch one for the pilot. Take the last three
blocks of that same batch and all ten confirmation blocks as the fresh
confirmation sample, in chronological order. The remaining middle four
blocks of the first batch are unused. No selected set may use the second
proposal batch in mixed releases. Restrict the saved randomized execution
order to the arms required in a block. No physical speedup is inferred from
the number of filtered executions.

| Label | Pilot | Confirmation | Question |
|---|---|---|---|
| split | Top three, width at most two | 10/13 joint | Main policy |
| top-two | First two, same width | 10/13 joint | Effect of widening search |
| split-pass | Same arms as split, first passing majority | 10/13 passing, only current and chosen | Cost and effect of asking for necessity |
| split-separate | Same arms, majority for each condition | 10/13 separately for each condition | Are marginal misses enough? |
| split-strict | Same as split | 9/10 joint on the ten confirmation blocks | Cost of lowering the conditional error bound to 11/1024 |
| two-gates | Top two, 9/10 joint on batch one | 9/10 joint on the confirmation batch | Prior policy, also show exact pruning |
| wide | Top three, all subsets | 10/13 joint | Stress only, maximum 128 executions |

For two-stage tasks the top-two and split pilots are identical. No
three-stage arm exists. A joint witness requires correct outputs of all
strict subarms before counting a miss. A corrupted singleton cannot
justify taking the pair. In the pass-only comparison a failed smaller
candidate has no role once the nominee is fixed. A separate behavioral
veto applies equally to all strategies. Scope labels describe **empirical**
minimality, not a population ground truth. Also report how many retained
arms themselves achieve more than ten joint witnesses on the untouched
requests.

All numbered claims will distinguish the original strategy, this separate
budget comparison and any later exploratory analyses. The direct evaluation
against published systems has to match access to the workload and decision
space. An offline detector or generative code patcher is not an equivalent
baseline for this trial.

### Uncertain outcomes in the external assessment

Before seeing any mixed or pipeline timings, add a stricter sensitivity
check to **every** policy in this allocation experiment. On 20 unused
requests, label an output-valid arm strongly timely with at least 17
target hits and strongly late with at most three. A strong minimal outcome
requires a strongly timely arm and strongly late proper nonempty subsets.
A strongly timely smaller arm establishes excess scope for a strongly
timely retained action. Any unclassified retained action stays unresolved
except for an actual failed output check, which takes priority. Never credit
a corrupted smaller version as a timing miss. Use the same extra behavioral
checks as for the primary assessment.

The descriptive cutoffs are deliberately separated. Under independent
identically distributed requests the binomial tail through three at one half
is 1351/1048576. A union bound for both directions over seven actions is
less than 0.019 for one release. This calculation concerns timing events
under the stated model. It is not a claim of independence of CPU timings,
observational tests, deployments, or behavior checks.
