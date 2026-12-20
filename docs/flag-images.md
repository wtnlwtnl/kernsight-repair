# Does a shorter wait pay for a stricter repair test?

## Physical comparison fixed before running

In the [permutation experiment](flag-runs.md) the band-19
calendar produced more timely alarms than the minimax calendar.
It must then use a stricter test on the actual repair. The ASE
archive has no alternative versions with which to observe that cost.
We have also seen the [previous image experiments](neutral-images.md).
Here we will make new measurements on those native programs.
This is a transfer of the stopping and pricing method **only**.
No model from the ASE archive runs on these programs.

The main contrast on 120 mixed releases is the number of
**complete rules supported in both later orders on BSDS500**,
minimum band 19 minus minimax, including all losses from silence,
early alarms, pilots, vetoes and confirmation. Show the paired
gains and losses in each direction. Keep both the count of
timely alarms and the final count. Compare to low reference
counts first even if it beats both. No claim about the population
frequency of these six edits. The remaining 60 runs are 20 forward,
20 reversed and 20 unchanged. Keep them all.

## Known detector and workloads

* Use the build, exact pixel oracle and linked calls in
  [the serial study](serial-images.md). Shuffle the 180 settings
  and the 200 training inputs per setting with seed 52190141.
  Use three warm calls and 16 full images to freeze the same
  median reference. Flag whenever pressure exceeds one. This is
  a binary outcome of one invocation, without a concurrent old
  build. A request passes the monitor if its total time is at most
  1.25 times the reference sum and every stage stays within 1.5
  times its own reference.
* Make one old-version call on each of the next 36 inputs and
  one installed call on each of the next 12. In each consecutive
  block of 12 use the top-left 64 by 64 region on four positions
  selected by the seeded design. Use full images elsewhere. For
  unchanged controls the installed binding equals the old one.
  There is no change in the planned mixture proportions.
* For the primary comparison, after measuring the table draw an
  independent uniform permutation of the 36 old calls using system
  randomness. Log it. Use the first 24 for calibration then 12 as
  the healthy live prefix. The last 12 installed calls follow in
  measured order. The test harness knows the boundary for the
  allocation. A detector never observes that boundary. This
  **sealed replay** implements exchangeability for the unchanged
  prefix even with drift in the clocks. For an unchanged control
  permute all 48 together so that h=24. The design does not
  grant a guarantee for live chronological deployment.
* As a sensitivity analysis repeat the primary procedures on
  the chronological order alone. In that order each sequence
  of twelve positions always includes four small regions.
  A period of drift or such blocking can break exchangeability.
  Retain separate results even when the two placements coincide.

## Price and opportunity

Run these fixed procedures on the shuffled histories. Charge the
actual monitoring stop or 24 plus the cost of the 16 reference
and 24 calibration calls. All physical histories continue through
the full window to permit method comparisons.

1. Low counts first, minimax, minimum band 19 and last band only.
   Take the maximum of actual alarm time and the specified band
   floor (8, 8, 19, 24) solely for the confirmation cutoffs.
   Also apply all four to chronological data.
2. For the **same** band-19 alarms and proposals, evaluate the
   original confirmation calendar (floor 8). This unpriced
   comparison separates changes due strictly to cutoffs.
   Do not use it as a replacement when the priced test fails.
3. Two consecutive flags on the single live stream, with no
   calibration panel cost. Use floor 8. This comparator has no
   overall error guarantee.
4. Use the 24 old records in panel order as partners, one per
   live record, on the same 48 calls. Withhold each partner
   until its live record. Use the earlier binary and filtered
   [paired rules](neutral.md), with the original downstream
   schedule. Under uniform permutation of the healthy rows,
   exchanging the next two remaining records is symmetric
   conditional on revealed pairs. This suffices for their
   one-sided vote assumptions. These are unmatched inputs.
   Do not assume the properties of the earlier same-input pairs
   apply in general. No paired procedure sees the panel count.

## From the trigger to an intervention

On a flag-based alarm rank by the original projection of
the two latest flagged live calls in the prefix. Both are
available since every selected threshold requires at least
two flags. The paired procedures use the latest two ordinary
or eligible comparison positions as in the earlier study.
Record whether the top two include all reversed operations
on mixtures. Use the entire ordered list to test all one-
and two-edit options. Use no future calls for ranking.
The first early alarm ends the attempt and is a failure.
As in the earlier experiment, we measure no further trial for
that method. Separately charge a possible wasted 21-call pilot
for each such early alarm.

Use three fresh, full-size inputs for the seven-way randomized
pilot. Share the pilot and each unique nominated set across
methods, using separate calls for different sets. Use the same
13 or 26 fresh confirmation requests with hidden random reversal
bits and every subset, even where a vote threshold would allow
early stopping. Use four edge tests. Measure all nominated sets
on all 200 test inputs in each direction. Count a supported
issuance only if **each** direction passes every nominal
condition on more than half of the rows and all designated
behavior guards pass. Record the two-order results on 100
larger DIV2K inputs with pixel scaling and separately on unchanged
absolute deadlines. Also report opposite-order claims and
the stricter joint margin on measured histories. No choosing a
calendar, threshold or direction after measurement. Record both
the physical execution counts and single-method charges.


## Results

Use the shuffled healthy prefix first. Of 120 mixtures, **98
signaled in time** at floor 19 versus 65 for minimax. On the
primary endpoint floor 19 gained 16 supported rules where
minimax had stayed silent and lost one in confirmation. It
gained in eleven of the twenty underlying triples, tied in
eight and lost in one. The 120 permutations are not independent
software faults. Against low counts first, gains and losses
were 12 and 2. The filtered paired rule with unmatched images
was closer, with four gains and two losses for floor 19.

|Calendar|Early|Timely|Median lag|Nominate|Supported|Opposite|500 bp|Calls|
|---|---:|---:|---:|---:|---:|---:|---:|---:|
|Low counts first|1|65|4|47|39|26|32|10,984|
|Minimax|0|65|7|44|34|25|27|11,029|
|Floor 19|1|98|5|64|49|36|41|12,421|
|Floor 24|1|98|5|64|49|33|41|12,421|
|Same alarm, unpriced|1|98|5|64|51|36|42|12,421|
|Two consecutive|21|99|3|67|52|40|44|9,150|
|Paired binary|0|3|11|2|1|0|0|7,843|
|Paired filtered|0|89|12|62|47|31|39|12,732|

Lag counts live records since deployment among timely alarms.
Every issued complete rule was supported in both measured orders
on the 200 test inputs at nominal thresholds. Opposite and 500 bp
are **confirmation** counts for the stronger unobserved-order
condition and the positive-radius joint test respectively.
The latter does not assert support at that radius on later
requests. Calls include reference, required calibration,
monitoring and decisions through the prescribed stop. If an early
signal also wastes a pilot, add 21 per such signal.

**Price of the signal.** For the exact same alarm, ranking,
invocations, assignments and held-out inputs, using the original
floor of 8 produced 51 successes. Two failed when charged the
stricter floor of 19. Using that unpriced comparator after this
alarm has no joint guarantee. Floor 24 returned the same 49 as
floor 19, losing three opposite-order claims. The two-consecutive
rule was faster and cheaper with three more supported decisions,
but produced twenty more early alarms in the changed group and
five in twenty shams versus zero. This is a trade, not a claim
to dominate simple screening.

**Where the rules apply.** The floor-19 ranking identified the
correct edit set within the first two positions on all 98 timely
mixtures. Of 64 nominations, 32 were pairs. Eleven supported
rules called for a smaller action on some assignments.
On the 100 larger inputs all 49 were supported with pixel
scaling and **zero** with absolute deadlines. All still met
the relative saving requirement, 15 met the fixed job test and
none passed all fixed stage tests. Treating those deadlines as
portable would change the conclusion.

In chronological order the four primary calendars had 5, 2, 5
and 5 early alarms and 39, 34, 46 and 46 supported decisions.
Floor 19 lost three and gained none relative to its permuted
replay. Do not extend the sealed-prefix randomization argument to
this chronological comparison. Across the other three groups of
20, no procedure issued a complete rule. Floor 19 triggered in
time on 19 reversed and no forward settings. It never triggered
on unchanged controls.

The full run cost 154,049 actual invocations including monitoring
to the horizon, all guard checks, all comparison procedures,
learning-free ranking, and the two assessment panels. This
includes 89,600 BSDS500 and 44,800 DIV2K assessment invocations.
There were 1,469 fresh confirmation bits. It took 1,572 s
elapsed on one pinned CPU, with a measured peak of 768 MiB.
The libraries and inputs were already prepared. See
[all decisions](../results/flag-images/decisions.jsonl.gz) and
[the comparison breakdown](../results/flag-images/study.json).

~~~sh
python scripts/flag_images_study.py --out results/flag-images --verify
~~~

For new timings use the input setup from
[the matched study](serial-images.md) and run
scripts/flag_images.py with --data and --div2k pointing to
the corresponding directories. Use a new destination and
expect fresh randomization and different clock readings.
