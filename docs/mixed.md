# Mixed deployments with real improvements at risk

This protocol follows the earlier 480 releases. In those trials a rollback of a
nonregressed worker was an identity operation. A release manifest could reveal
that fact and the time cost of including it could be zero. Here **every binding
changes**, including bindings that get faster. The goal is to measure when an
unnecessary rollback destroys a benefit, and whether a job-level change detector
can mask a useful action. This is a new experiment on familiar changes with
new requests. It is exploratory. No timings from this experiment were inspected
in choosing the design. The procedure does not know the directions of the
changes. The historical pairs are the eight [GSO changes](function-replay.md).

## Workload

Enumerate all 56 unordered triples. For each triple run ten deployments once,
in one shuffled order using seed 994203. Shuffle worker positions. Each
component either advances from the base to the optimized implementation or
reverses that direction. The latter is called a reversal. Its label describes
code provenance, without asserting that a timing effect is measurable. Use
the earlier request generators and call counts. There is no selection for
agreement with the intended performance direction.

| Type per triple | Reversed | Forward | Additional demand after deployment |
|---|---|---|---|
| 3 single | one, in turn | two | none |
| 3 double | two, in turn | one | none |
| 1 triple | three | none | none |
| 1 forward | none | three | none |
| 1 volume | none | three | one random worker, 3 times, visible |
| 1 unmetered | none | three | one random worker, 12 times, absent from counters |

The 336 single and double reversals are the primary population. Keep all 168
controls. The 56 triple reversals stress the two-worker action limit and are
reported separately. Unmetered calls model additional work per advertised
unit, with identical real demand in all post-deployment arms. Workers share
no mutable state. This is a controlled serial workload with no RPCs.

Warm the previous table on three untimed batches. Record **all** calls through
12 changed jobs, with switch uniform on indices 20 to 28. Compute decisions
from prefixes only. Compare the original [job detector](jobs.md) to a monitor
that stops on that condition **or** two consecutive per-call slowdowns of
the same worker above max(1.5, 1 plus four scaled MADs of its 16 warm ratios).
The 1.5 factor matches the health limit. No hysteresis across different
workers. One alarm only, with no action before a deployment. Every method uses
only the first stopping time of its own policy and the same warm reference.
Use the existing projected excess ranking at that time. Report a first-root
hit, coverage by the first two and exact recovery including missed cases.

## At most two prespecified tests per bounded policy

We freeze the [earlier strategies](jobs.md) per detector including their
thresholds. Use ten fresh randomized complete blocks on each of the first
screen, second screen and confirmation. The role of this experiment is a
paired comparison. Generate all eight configurations per block for benchmark
purposes. Each policy consumes only the arms needed for its prechosen
comparison. No method can search these configurations for the fastest arm.
The later full-factorial assessment is disjoint. Inputs use a new seed per
block, reconstructed independently per arm. Compare each complete output
against the unchanged deployment. Arm order is uniformly shuffled.

- **Release** rolls back the entire release at an eligible alarm. **Checked
  release** screens and confirms that same action with the total-only rule.
  These policies can change three components in one action.
- **Top** screens and confirms the first worker under that same total-only rule.
- **Total**, **phase**, **necessary**, and **adaptive** follow the previous
  protocol. **Scheduled phase** uses the adaptive proposal rule, with the
  per-component health checks and without the member comparisons. This
  separates scheduling from the effect of deletion.
- **Threshold** proposes all of the first two whose per-call times exceed the
  health limit on both alarm observations. If empty it proposes the first.
  Use the total plus phase health check. On a failed double try the top worker
  alone. On a failed singleton try the pair. This compares a simple policy
  based on observed thresholds under the same maximum number of proposals.

Physically switch only the adaptive policy using the combined monitor,
through the live local dispatch table. Confirm via that binding in the third
batch and undo any failure. Replay other policies on the randomized blocks.
The action budget for each policy is distinct from benchmarking cost. Track
actual evidence requirements per method, including confirmation. Compute
both detector decisions even when the earlier monitor has already triggered.
The second clock is a counterfactual on the saved stream from the original
deployment. No intervention affects this common prefix.

## Assessment independent of all three decision batches

Execute a fourth batch of **20 new blocks**, all eight configurations even
when nobody acted. These calls cannot be used to rank, decide, confirm, or
rescue an action. Report all of the following on each common population.

1. **Exact set** means retaining precisely the reversed workers. Also count
   incomplete sets and sets containing an extra worker. **Verified exact**
   additionally requires that all assessment outputs agree with control,
   the median paired reduction in job time exceeds 20% and median job time
   falls within the total limit. This common endpoint has no win-count or
   local component condition. Track this timing and output endpoint without
   set identity as well.
2. For every retained action S, report remaining component health violations.
   Count **local harm** when the median paired increase of a restored
   component over S with that member removed exceeds 20%. This outcome does
   not use provenance. Report separately whether a strict nonempty subset
   has equal outputs, meets the total endpoint and is at least 5% faster
   than S by paired median. A dominated action can include a useful change.
3. For any single or double case, did **some** one- or two-worker restoration
   satisfy the common endpoint on the untouched assessment? Count such
   opportunities obscured by the total monitor and the subset recovered
   under the combined monitor. This is an optimistic retrospective diagnostic,
   never a baseline allowed access to future outcomes.
4. Describe retained gain including zeros for no action, false alarms on
   controls, first diagnostic rank, rechecks, deployment/audit decisions
   and budget. Include leave-one-change-out sensitivity over the eight
   distinct historical changes. Triples overlap and are not independent
   projects. Do not present a test on 560 independent deployments or tune
   a revised strategy from the assessment set.

The extra computation is for observation, outside the operational path.
The study concerns a controlled CPU workload on one machine. Values can
depend on co-runners, order, memory reuse, cache warming and the imputed
counts. All requests are executed in isolated input copies within the same
interpreter. This setup cannot make the conditional win assumptions true
by design.

## Running and checking

Use the research environment and review the pinned function sources first.
Run timing experiments by themselves. To replay saved data use only the last
command. The fresh run creates a compressed file for each deployment under
runs/mixed/progress and then joins them in scheduled order. A failed run may
resume on the same machine with the same code by adding --resume. Do not use
this to repeat completed releases. Raw durations, arm orders, request seeds,
output comparisons and actual decisions are retained.

```bash
python scripts/replay_functions.py --fetch --check-only
python scripts/mixed_releases.py
python scripts/mixed_releases.py --verify --out results/mixed
```

The combined monitor is available via the optional monitor_components=True
keyword in both kernsight.jobs.detect and kernsight.controller.respond.
The default keeps the aggregate-only behavior for earlier protocols. The
benchmark counts executions of the arms necessary for evidence. A production
adapter may measure more. In particular respond always runs four configurations
in its confirmation batch and any second screen.
