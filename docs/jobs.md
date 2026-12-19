# Integrating detection and repair with real revision bodies

This is a second, exploratory experiment following inspection of the eight
isolated GSO function timings. Freeze the job design before running a full
batch. It tests a controlled software regression built by reversing actual
optimizations. The surrounding serial workload and release schedule are
constructed. None of the underlying pull requests is claimed to have caused
such an incident in production.

Build eight job templates from the sorted keys of the function manifest.
Template i has three workers from positions i, i+2 and i+5 modulo eight.
Every worker runs on every request. Shuffle the worker positions for each
episode. A worker repeats its deterministic operation on the same input to
form a batch. Choose fixed repetition counts from the preliminary single-call
medians, in key order (1, 8, 2, 12, 2, 2, 2, 1). Recreate independent but
equal inputs before timing. All returned values must compare equal across arms.
In each episode arm the monitor after 16 warm requests following preheating.
At a random request in [20, 28], bind all workers to the new release. A
regressed worker executes its actual predecessor body. Other workers retain
their optimized body. Proposed edits restore the earlier dispatch binding for
specific workers. The decision code sees timings, batch counts and opaque
worker slots. It must never inspect code, revision IDs or scenario labels.

Use seed 48293 with eight shuffled repetitions per template for each of five
conditions (320 runs). **single** degrades the first listed key, **mixed**
adds a threefold volume increase on a healthy second worker, **double**
degrades both the first and second keys, **load** triples only the second
worker's volume and **steady** has no functional change. Include every
injection and control. Never select on observed slowdown. The order refers
to template positions before shuffling. The first two conditions yield 128
single regressions. Position-independent volume counts are observable.

For warm per-call medians b and current repetitions c, a serial job has a
reference time B equal to the sum of c times b. Alarm if the ratio between
time and B exceeds max(1.25, 1+4 scaled MAD of warm ratios) twice in a row.
Stop on the first alarm or after 12 changed jobs. Compare worker ranks by
time, raw excess, a standardized contrast, and a volume-adjusted projection.
The latter ranks each worker by the worst over the two observations of

    (elapsed_worker - calls * b) / max(0.2 * elapsed_total, elapsed_total - 1.5 * B)

The denominator is the necessary reduction under the declared paired margin
and health limit, with a positive bound. This score estimates how much of the
required reduction a single reversion might explain. It has no causal guarantee.

Probe the top worker first, with ten randomized pairs. Apply the original
paired rule to total time and require median time of every edited-arm worker
within 1.5 times its count-adjusted reference. If this fails but the top
worker's own median paired improvement exceeds 20% with consistent outputs,
try both top workers in one edit. Otherwise try only the runner-up. The
second candidate always uses newly drawn inputs. The same two-test correction
applies. Record the total-only decision for the measured first proposal.
Apply the first passing dispatch table to the local job and repeat on ten
fresh pairs. Undo a failed audit or exception. Count only a retained edit
matching the affected worker set exactly. Tabulate retained partial and
superfluous edits separately. A matching label alone never certifies benefit.
