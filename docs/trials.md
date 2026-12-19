# Intervention protocol

## Decision and evidence

The decision unit is a release incident. A local application can replay the same
input, create an isolated configuration and check functional equivalence. Every
release toggles the same six settings. No inference function receives the active
workload type, injected change time, expected repair or evaluation scores.
Use timing and processor observations to rank the affected execution stage,
then try at most two single-field reversions from its change set. No arbitrary
command execution and no writes to system configuration.

Allow ten **fresh** input pairs per proposed edit. For every pair draw a fair
independent order coin before timing both variants. A win requires a wall-time
reduction strictly above 20%. Require every output check, a median within the
pre-declared healthy latency envelope and a one-sided binomial tail at most
0.05 / 2 per edit (at least 9 of 10 wins). Do not stop after a good intermediate
prefix. Reserve independent batches for post-decision scoring and rollback.
Blinded decisions and alternatives are scored on identical evidence.

If, conditional on all earlier evidence, the chance of a win under an ineffective
edit is at most 1/2 at every pair, the win count is stochastically dominated by
Binomial(10, 1/2). Couple each indicator to an independent uniform variate with
its conditional success probability as the cutoff. Increasing all cutoffs to
1/2 can only add wins. A union bound over two candidates controls the probability
of accepting any such edit per alarm, with no independence requirement between
edits. The probability of 9 or more successes is 11/1024, hence the discrete
upper bound for two null probes is 22/1024. This bound concerns false attribution
under the specified conditional null. It cannot bound semantic breakage, future
workloads, hidden shared state, or risk over many incidents. Randomized order
helps with drift under a sharp no-effect null without carryover. It does not prove
the assumption for arbitrary noisy or interacting actions.

## Cases

Use a read-only in-memory SQLite catalog, Python transformation code and standard
codecs. Vary inputs, change time and working set. Include a logging or load shift
that persists regardless of edits, a temporary overload that resolves before
validation, incompatible rollbacks that change results, and unchanged controls.
The evaluation includes every episode, including cases where the detector misses.
Report all accepted actions by scenario, held-out benefit, unsafe or unnecessary
actions, verification time and the number of probes. An explicit post-check
must reverse any failed commit in the private application instance. The benchmark
measures selection from an existing change set, not synthesis of novel fixes.

## Execution batches

A 13-scenario smoke test was used to exercise all decision paths. The reporting
run uses seeds 50281 and 77213 with 30 shuffled episodes per scenario per seed.
Each episode has a fresh random request sequence and a workload size drawn from
0.35, 0.65, 1.0 or 1.25. Both edit candidates see the same ten input batches and
independently randomized orders per candidate. Audit batches are freshly drawn.
The benchmark executes both alternatives to permit paired comparisons even if
the first passes. Reported sequential probe time counts only the required
candidate prefix and excludes input generation, the decision loop and final
audit. The emitted per-episode log records individual timings. Run in a quiet
environment. No numerical timing assertion is a unit test.

Six single-route regressions are the repair-yield population. The other seven
scenarios are a normal release, a permanent load increase, a traffic burst that
ends after five changed requests, two incompatible reversions, a compatibility
failure first observable on audit, and a compound workload. The compound case
has no designated single-edit solution. Independent post-checks can still find
a timing improvement there. Reporting it separately avoids calling a partial
fix a completed repair. The historical measurement script exercised a warmed
application instance, not a fresh OS process per trial.

## Secondary analyses after seeing the initial traces

We recompute choices on the fixed recordings. Require output checks and the
health limit in all of the following additional policies except *only-gain*.
*before-after* compares the edited median with the last two triggering
requests. *median-arms* compares it with the untreated probe median.
*median-pairs* compares the median within-pair reduction with the 20% margin.
*only-gain* removes the absolute health criterion while retaining the paired
test and output check. All share the same fresh, fixed audit criterion. Their
choices use logged probes, so this compares decision rules on the same inputs.

The rejection-only optimization can omit calls when a prior output differs,
when even all remaining wins could not reach the required count, or when
padding unseen times with zeros already yields an unhealthy median. For a
fixed stream these conditions cannot change any acceptance. We count consumed
pairs and sum recorded execution time in the retained prefixes, excluding audit,
bookkeeping and batch generation. This is a replay estimate.

For a separate prospective time experiment, fix the order of the candidate
lists and the health limits from the 780 recorded episodes. Restrict the
time comparison to alarms with actual probes. Generate new batches with seed
81731 and run **both** the full and lazy procedure for each case, choosing
the procedure order by coin flip. For each procedure separately warm the
service, reuse the same inputs and order coins, and stop at the first eligible
candidate. Include all verification logic and both executions, excluding
preparation, detection and the deployment audit. No action is committed. New
noisy executions need not select the same candidate. Disagreement is reported
alongside time and execution count. This is a throughput check on the same
cases, not a second set of repairable incidents.
