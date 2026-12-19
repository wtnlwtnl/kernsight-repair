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
