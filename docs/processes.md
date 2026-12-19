# Can propagation-aware ranking change which repair survives?

## Scope of this additional experiment

This prospective case study connects the first alarm to a **live** action
when parent and child calls overlap. It follows the [telemetry study](propagation.md),
the [pilot design](pilot.md) and the output-equivalence preflight of the
[linked workloads](pipelines.md). Mixed-release timing has started. We
have seen progress lines but have not computed its decisions or any
two-stage timings. We have not yet built or timed this six-process benchmark.
The question is whether subtracting measured waiting time helps the actual
repair decision, with all other rules fixed. No supervised ranking model
is transferred. It tests the underlying measurement idea under direct
control of the executable versions.

Each replica has six local processes. They build the six sections of a
single report, using the range, orders, JSON, graph, compressed and token
workloads in pipelines.py. Pin the entire group to up to three CPU cores.
A process computes its section, invokes its children through private pipes,
and waits for their replies before returning. A chain and a branching
tree use the same operations. In the tree the root invokes two children,
the first child invokes two grandchildren and the second one invokes one.
Siblings are dispatched before collecting any result. No injected sleeps,
external service or remote write is used.

For every layout and input regime execute all 64 assignments of the two
implementations (codes 0 and 3) to the preceding release. Flip all six
bindings in the installed release. For each layout and regime include
16 sham deployments, with starting masks divisible by four, unchanged at
the switch. The two regimes are long and mixture as defined by the linked
workloads. This gives 256 changes and 64 shams. Randomize the assignment
of workloads to process positions and the order of episodes by seed
753901. Repeat the same placement and input stream for a given orientation,
regime and sham flag under both layouts. Individual requests use new seeds.
Inputs for each section are generated in the corresponding process before
timing and read identically on all arms of one request. Full decoded results
are compared. The time contract concerns the root span from entry to
return, including downstream communication. Dispatch of the request from
the driver, request construction, activation commands, comparisons and
evidence logging are outside this timer. Report host wall time separately.

## Choices before any timing

Preheat three requests. Use the aggregate two-observation detector on root
time with a fixed count of one. Use its 16-request baseline, switch at
a random position in 20 through 28, and observe at most 12 changed
requests. An earlier false alarm consumes the trial. Do not accept a
proposed action before a change. Use the earlier of exhaustion and the
first alarm to end monitoring. The primary target is root time within
1.5 times its warm median and strictly below 80% of the installed time
on the same request. There are no local duration caps in this application.

Compare these initial rankings. For each service take the smaller excess
over its warm median across the two alarm requests, descending. This is the
same conservative aggregation as the earlier projection without rescaling.
Resolve ties by process position. Every ranker gets the same two readings,
including the unlinked baseline.

- **Inclusive** uses every server's wall time, which includes waiting.
- **Exclusive** subtracts the union length of waiting intervals on the
  caller's clock. This is the primary policy.
- **Sum** subtracts the sum of the individual client durations, floored
  at zero. On a chain this must have the same ranking as exclusive.
- **Relative** divides the inclusive excess by the corresponding warm
  median before taking the smaller of the two values.
- **CPU** uses local process CPU time instead of wall time. This is a
  strong alternative when the service CPU clock is measurable.

For each arm ranking execute the [three-request pilot](pilot.md) on all
singletons and pairs in its first three slots, followed by conditional
13-block confirmation on its one nominee. Prune only exact futility.
Filter one common random arm order per request to the required masks.
The intervention is an actual binding change communicated to all
processes. Confirm on the changed implementation and its smaller subsets.
Return to the installed release on rejection or exception. Apply the
separate boundary-input check only after successful confirmation, on
the confirmed version and the installed version. A difference vetoes
retention. This guard costs two additional invocations outside the
73-execution maximum. A retained action leaves the changed bindings
active until the next experimental condition. Reset the replica between
conditions. Neither identities nor the injected orientations can determine
a decision.

Independent rankers may have exactly the same ordered shortlist. Execute
one physical run per distinct shortlist, mapping identical policies to
the same transaction. Shuffle transaction order. For a given episode
use the same request seeds and activation-independent randomized order
for all rankers. Different shortlists can yield different measurements of
a common arm. These are actual separate executions, not identical timing
records. Reversal, perturbation and admission in this laboratory do not
model persistent state, production load, distributed clocks or service
restarts.

## Assessment and reporting

Freeze every choice before 20 unused requests. Measure the union of the
retained sets and all their subsets, including the installed deployment,
on shared inputs. Check the corresponding boundary outputs too. If nobody
acts no reference measurements are needed. Never infer that no solution
existed from an abstention. Use empirical majority feasibility, strict
inclusion minimality among subsets, strong assessment (17 and 3),
behavior vetoes, visits, number of calls and retention. The primary paired
comparison is the number of changed deployments with a minimal retained
action for exclusive versus inclusive. Account for common successes,
disagreements, missed triggers and controls. Break down by layout and
regime. Treat this as one controlled system with 64 recurring orientations,
not 256 independent applications. Report the cost of checking all rankers
separately from the work done by one controller on a trigger. No individual
procedure can inspect other procedures' outputs. The main claim must remain
conditional on the measured outcome, including ties or a disadvantage to
the proposed ranking.

## What survived actual dispatch

[Episode records](../results/processes/processes.jsonl.gz) and
[recomputed results](../results/processes/processes.json). The complete
collection took 448 seconds on a set of three cores. Other studies
ran on distinct CPU IDs on the same host. We measured 11,501 prefix
calls, 10,729 transaction calls across 295 distinct experiments and
1,722 assessment calls.

Three quarters of the 128 long-input changes did not
produce a confirmed action under the exclusive rule. The primary
comparison below includes the entire denominator across both regimes.
Of 256 changes, 6 consumed the opportunity early and 93 issued a timely
alarm. On the 64 shams there were two early and two timely alarms and
zero retained actions under every method.

|Ranker|Chain minimal / 128|Tree minimal / 128|Kept / 256|Excess|Late|Strong minimal|Decision calls|
|---|---:|---:|---:|---:|---:|---:|---:|
|Inclusive|11|15|31|1|4|23|3,341|
|Relative|12|13|27|0|2|22|3,269|
|CPU|16|14|32|1|1|23|3,487|
|Subtract sum|16|15|32|0|1|24|3,547|
|Subtract union|16|14|31|0|1|23|3,477|

Excluding the union of waits changed 90 shortlists relative to inclusive
time. There were 22 shared minimal outcomes, eight unique to exclusion
and four unique to inclusion. On chains the corresponding numbers were
10, six and one. On trees they were 12, two and three. The CPU clock
tied exclusion overall. The sum ranked one more case successfully, even
though it double counts overlapping intervals. These data cannot
establish a superiority of the exclusive clock. The count of strong
outcomes tied at 23 for the two primary rankers. All minimal outcomes
were in the long regime. In the short/long mixture the only retained
action came from inclusive time and was late. The variable workload
is therefore a serious limitation. No outcomes were measured on
unselected branches where every method abstained.

The decision-call column covers the 256 changed deployments, excluding
separate output guards and the common trace. It counts the calls each
controller needed. Identical shortlists shared individual transactions.
Use a trusted POSIX machine with the experiment dependencies installed.

```bash
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 taskset -c 0-2 python scripts/process_trial.py
python scripts/process_trial.py --out results/processes --verify
```

Adjust the CPU IDs to the machine. The second command requires no
affinity or benchmark execution.
