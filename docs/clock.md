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
