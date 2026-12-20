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
