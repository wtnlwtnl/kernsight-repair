# Can the new alarm stop without waiting?

## Design after the deferred rule and before a new comparison

The [earlier correction](neutral-proof.md) keeps the binary
detector and may wait for a second detector to release. Its
maximum wait is two requests. The primary [fresh experiment](neutral-images.md)
is in progress and remains unchanged. This question arose after
seeing the earlier alarm comparisons, including individual
delayed cases. We have run numerical recursions to design the
following rule. Its empirical evaluation is exploratory.

When the informative stream crosses, stop **now**. Let t be
that calendar position. Keep the binary detector's last two
live inputs if it crosses simultaneously. Otherwise take the
two most recent positive inputs of the informative detector.
The position used to select the confirmation requirements
can differ from the number of requests actually consumed.

* If t falls outside {14,15,22,23}, use t.
* A simultaneous binary alarm always keeps t.
* At 14 or 22 check whether the binary detector would cross on
  one further positive vote. If so use t. This calculation
  reads no future data.
* In other cases at these four positions take the next
  confirmation band (16 or 24). Do not wait and do not charge
  any monitoring execution that did not happen.

Keep the same conditions as in the [signed rule](neutral.md).
At t charge **one** if t is within the unchanged prefix, even
if the confirmation band belongs to a later time. Use the
selected conditional bound only for a timely alert. The
existing counterexample rules out immediate release with
the unadjusted requirements.

The question is whether this choice is the largest allowed
by the three specified conditional bounds in the following
family. Keep the usual schedule off the four positions and
allow independent integer cutoffs at them. At a crossing use
the regular band if at most that many additional positive
votes in a row would bring the binary detector across.
Otherwise use the next band. Check all 25 unchanged lengths
for the candidate by two finite algorithms. For each coordinate
try a one-step increase with every other cutoff set to zero.
Use monotonicity to account for all other settings. A bound
above 5% alone does not prove that a particular timing
population can reach it.

After the proof count alarm advances and lost or gained timely
alarms against the deferred procedure. Also compare the selected
confirmation bands. Include both earlier cohorts, the new
360-setting panel when complete and downstream package trials.
Count all early alarms on sham, all executed comparisons through
each signal, and every outcome censored by incomplete recordings.
For the historical GSO experiment distinguish its own m+12
horizon from the fixed 24 positions. This comparison concerns
monitoring and the applicable requirements only. Give **no**
repair credit to a changed alarm without new measurements.

## Result and proof

The admissible distance limits, in order at t=14,15,22,23, are
exactly the coordinatewise lower set of **(1,0,1,0)** for the
stated test of the three schedules. In particular, four of
the 4,096 possibilities pass this certificate. The same-day
binary requirements are preserved. A simultaneous binary
crossing has distance zero. The chosen band is at least as
early as the release of the deferred rule, on every completion
of the observations.

**Why a distance calculation works.** At a signed crossing
the last observation is positive. Any trailing window of a
binary continuation has the most positives when all subsequent
observations are positive. The distance d to the binary alarm
therefore lies in 0..7. At 14 and 22, d=1 means the binary rule
could still release one step later within the current band.
For d at least two, every continuation is stuck until the next
band. At 15 and 23 only an actual binary crossing retains the
current band. The new index is in the earliest band in which
the deferred procedure could possibly release. This explains
the choice, but does not prove the bound because earlier release
can create an early alarm.

**Accounting.** Use the [previous recursion](neutral-proof.md)
until the first informative crossing. No pending state is needed.
At such a leaf at time t, regardless of the distance, use cost
one if t is at most m. Otherwise use the conditional confirmation
bound at the chosen index. The index depends only on information
already available when stopping. Thus the conditional accounting
for a fresh pilot and new fair draws still applies. For all three
schedules and all 25 unchanged lengths the resulting bounds are
identical to those for the deferred rule. In each case the largest
is 104019/2097152 or 4.96001244%, attained at m=24.

**Why not keep an earlier band more often?** Each cutoff may
be any integer in 0..7. Increasing a cutoff cannot change the
stopping time, early status or transition. It can only raise
the conditional upper cost because an earlier band has a
weakly higher charge. Thus every bound in the recursion is
nondecreasing in each coordinate. Any vector outside the stated
lower set dominates at least one of these vectors, whose priority
bounds already exceed the target.

|Cutoffs at 14,15,22,23|Worst m|Priority upper bound|
|---|---:|---:|
|2,0,0,0|8|5.123622%|
|0,1,0,0|8|5.310421%|
|0,0,2,0|16|5.007318%|
|0,0,0,1|16|5.081709%|

This proves maximality for this upper-bound criterion and family
only. An alternative test or a finer assignment of costs might
admit a different choice. Neither an advantage in new-project
accuracy nor a complete ranking of policies follows.

**Independent check.** The run-length implementation has 704
states. The C++ checker stores 177,846 actual pairs of bit suffixes
and has a separate table of integer costs. It advances the
calendar window on every step, the informative window only on
nonzero steps and explicitly counts how many hypothetical ones
reach the binary threshold. All seven sets of 25 upper bounds
match exactly.

## Reanalysis on existing measurement histories

The earlier matched native campaign had 115 timely alarms in
120 mixtures under both signed rules. Immediate notification
advanced nine by one request each, cutting monitoring cost
from 5,786 to 5,768 calls. All nine changed the input pair
used for ranking. Five were one positive vote short of a binary
alarm at 14 or 22, so retained the regular band. Four needed
the next band. In all 115 the resulting band matched the one
actually used by the deferred procedure. One sham alarm remains
among the 20 unchanged settings. No forward setting signaled.
The 20 reversed releases retained all 20 timely alarms with
one advance.

On the 336 historical GSO mixtures, ten alarms advanced, one
of them by two requests. Five of those advances changed ranking
inputs. One further signed signal fit before the planned end
of m+12. Costs through that horizon fell from 16,262 to 16,240
calls. The extra detection is censored for the deferred rule
at the full 24-position horizon. Neither method alarmed on
the 56 forward or 56 sham controls. The new index agreed with
the deferred band in all 298 cases with two timely alarms.

## Use and reproduce

In the portable experiment, choose one of the three serial
detectors and either the default binary monitor, the deferred
`--skip-idle` option or the adjusted `--immediate` option. A
record made with immediate release contains the measured
position, physical charges, input indices, binary distance and
confirmation schedule. For example a crossing at 14 with
distance seven uses the confirmation requirements of position
16 while recording only 14 pairs. See [the lab](lab.md).

~~~sh
python scripts/immediate_proof.py --verify
python scripts/immediate_study.py --cohort serial-images --verify
python scripts/immediate_study.py --cohort shadow --verify
python -m pytest tests/test_immediate.py tests/test_serial_lab.py
mkdir -p runs
g++ -std=c++17 -Wall -Wextra -Werror -O3 scripts/immediate_check.cpp -o runs/check-immediate
runs/check-immediate > runs/immediate.txt
python scripts/immediate_proof.py --source runs/immediate.txt --verify
~~~
