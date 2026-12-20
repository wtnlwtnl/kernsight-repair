# Does sharing prepared inputs hide a valid migration?

This protocol follows the complete [Polars migration](engine-change.md).
Among 455 primary jobs, 304 triggered in time, 172 produced a proposal,
one met the original target and zero retained a complete rule.
We observed a striking order imbalance among the 115 proposed pairs.
On their 13 confirmation inputs, a candidate hit about 67% of the time
when the control ran before it and 26% otherwise. Random order by
itself cannot ensure that both versions within a comparison face the
same costs of being first. The independently assessed panel has eight
bindings per request. The decision panel for a pair has four. The
monitor, by contrast, measures each job on newly prepared data.

We specified the following randomized experiment after this observation,
before any new execution. We know some other timing effects on SQLite
and only preflight and progress for a shared-site study. The earlier
zero stands. This new experiment concerns evaluation protocol, not
an attempt to change the previous votes or choose a favorable schedule
at the same trigger.

## Design

Freeze every trigger, trace, estimate, candidate order, job and
version of the primary 455 changes and 91 shams. Leave the early
and absent trials as nonreturns. Run all 304 timely changes plus
12 timely shams in shuffled order, seed 54430341. Do not restrict
to earlier nominations. Use Polars 2.0.0 and the same worker, single
CPU, report implementation and independent oracle. Use fresh disjoint
input tickets. For each timely case take the same sequence of new
requests and the same random binding order on each request through
two decision periods. Independently randomize which of the following
two periods is first by case.

* **Shared** prepares the data, oracle and expressions once per matched
  request. Time materialization of each required binding and compare
  all answers at the end, as in the original trial.
* **Separate** repeats this complete preparation per binding with the
  identical seed. Run the normal worker with just that binding.
  Check its outputs immediately outside the timer. This places
  each version first after its own preparation. The cost of input
  generation and verification can rise even with equal job counts.
  The same process stays alive. We do not flush caches.

Each period runs the complete pilot and only the required confirmation
bindings, charging at most 73 job executions, with no retries and no
pruning. Actions can diverge or disappear. When they differ restrict
the same full permutation to each required family, preserving all
common relative positions. Use the original fixed four boundary
inputs on all bindings. Apply the check to every returned action.
Hold all outcomes and pilot choices fixed before using any assessment
data. Time whole decision periods including preparation and IPC.
Charge behavior probes separately. Save per-query measurements and
verdicts, requested binding order and source identities.

## Two independent assessments

Use 64 more requests in two assessment periods per episode. One is
separate, measuring each version as a job on a prepared input, the
same context as the reference monitor. This is the **primary target**.
The other shares preparation, as in the original assessment. Apply both
to the same independent inputs and all eight versions, including three
overrides. Randomize order of assessment periods independently of
decision order. Randomize versions by request, sharing the permutation
between these periods. Use a new draw for every request. Both policies
use exactly the same two assessments and original reference. Recheck
limits on more than 32 requests for each condition. An unqualified
subset tied at 32 cannot prove a miss. A behavioral loss vetoes an
assigned binding.

## Outcomes

The primary contrast counts independent support of the complete rule at
the original numerical settings under separate assessment. Subtract
the count using shared decisions from the count using separate decisions
on the 455 changes. Count individual gains and losses. Conditional on
the other randomized slots, under the sharp null that the assignment
of decision periods does not affect any verdict (including carryover),
the number favoring separate decisions on discordances has a fair
binomial law. Use an exact two-sided test at 0.05 with the absolute
paired difference. The inference concerns these jobs and this assignment.
No population inference across software projects is warranted. It is
different from the per-trial timing tests.

Also report the reverse context, anchor outcomes, fixed actions and
the single-switch rule, supports at five points, failures and shams,
and per-input control-first versus candidate-first counts. The secondary
checks are descriptive. Preserve timing cost, including unsuccessful
attempts. A change to the result can involve input materialization,
memory allocation, delayed checking, interference, scheduling and
timing noise. This comparison cannot isolate a hardware mechanism.
