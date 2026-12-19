# Does an alarm use any post-injection evidence?

This is a diagnostic follow-up to the [propagation test](propagation.md).
A ten-second bin labelled t contains completions strictly before t.
For 1,209 complete recordings the annotated intervention is at exactly
240 seconds. A decision at this instant has not observed the new bin.
The initial protocol uses inclusive endpoints, reflecting its online
timing metric. After scoring it we counted first decisions at zero delay.
Of 1,422 episodes D1 issued 833 such decisions, accounting for 75 top-one
credits. F issued ten for zero credit and D issued 28 for one credit. On the
chronological test D1 obtained 22 of 30 credits on this boundary.
Consequently we do not use its inclusive score as the only comparison.

Use the same service slots, transformations, clock, group splits and purged
time split as before. Keep the short trial as a miss. Report these checks.

1. Score archived first alarms without retries. Require strictly positive
   delay, then at least one complete ten-second bin. Record the number of
   exact boundary decisions and credits for each method.
2. Refit F, D1 and D on strict labels, counting equality as a negative in
   training and as part of the calibration prefix. Confirm using the first
   decision only with delay strictly positive through 120 seconds inclusive.
3. Repeat this refit after removing zero to four initial bins per recording
   by a draw from NumPy default_rng(90817), before feature calculation.
   Leave 36 consecutive bins for every recording in both refits, enough
   to score through the full deadline. Keep the fixed service rosters
   from the earlier experiment and the earlier metric carry-forward.
   The starting point is altered only for the contrasts and monitor, not
   for calendar splits. Alarm times remain measured in original seconds.

F uses unlinked summaries. D and D1 add timing and error links. The main
outcome is paired D minus F. D versus D1 tests the role of temporal
contrasts. No claim of new independent test data follows from these checks.
Varying the feature origin cannot remove telemetry artifacts at injection
or independence problems across deployments. The raw archive has no
randomized distribution of injection delays and no untreated run of
equal length.

## Results under strict scoring

Each cell is the unconditional top-one yield at strictly positive delay.
Scores are tie-weighted. F and D have identical channel processing until
the additional linked signals. D1 uses those same linked channels but
only the reference shift and the one-bin contrast. All models share the
same splits within each row.

| Origin and learning protocol | Cases | F | D | D1 | D minus F |
|---|---:|---:|---:|---:|---:|
| Original models, rescore only | 1,422 | 45.64% | 51.34% | 18.00% | +5.70 pp |
| Strict refit | 1,422 | 53.02% | 59.28% | 61.29% | +6.26 pp |
| Strict refit, shifted start | 1,422 | 53.09% | 60.41% | 61.32% | +7.31 pp |
| Original, later records | 427 | 45.55% | 52.46% | 1.87% | +6.91 pp |
| Strict refit, later records | 427 | 55.04% | 60.19% | 55.04% | +5.15 pp |
| Shifted start, later records | 427 | 47.54% | 57.85% | 56.21% | +10.30 pp |

For the strict refit on held-out types, D gains on 197 and loses on 108
records against F. Its type-bootstrap interval for the event-weighted
difference is +0.77 to +11.03 points. Requiring at least ten seconds of
post-onset time gives 59.21% and 52.95%. The sign against F survives both
changes to the clock. D1's apparent large deficit in the original run
disappears after changing which examples are positive and which requests
can calibrate the alarm. It is slightly ahead on type holdouts and behind
on calendar holdouts. Do not treat temporal aggregation as a consistent
improvement over D1. The archive contains the [two refits and rescore](../results/clocks/clock.json).
